param(
    [Parameter(Mandatory)][ValidateSet('start','stop','status')][string]$Action,
    [string]$CameraHost = '192.168.1.178',
    [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$hardware = Join-Path (Split-Path $root) 'final year project'
$stage2e = Join-Path $hardware 'stage2e'
$evidence = Join-Path $stage2e 'evidence-stage2f'
$python = Join-Path $env:LOCALAPPDATA 'Programs/Python/Python313/python.exe'
$syncPython = Join-Path $backend '.venv-stage2b/Scripts/python.exe'
$ocrPython = Join-Path $hardware 'ocr_experiment/pretrained_ocr_benchmark/.venv/Scripts/python.exe'
$runtime = Join-Path $env:LOCALAPPDATA 'LUMEN/stage2k'
$api = 'http://127.0.0.1:8001'
$ui = 'http://127.0.0.1:5173'
$ports = @{ receiver=8002; backend=8001; frontend=5173; led=8010 }
$ledHost = '192.168.1.140'
$order = @('receiver','sync','backend','led','frontend')

function Resolve-LumenNode {
    $override = [Environment]::GetEnvironmentVariable('NODE_EXE')
    if ($override) {
        if ($override -notmatch '^(?:[A-Za-z]:[/\\]|\\\\)' -or
            [IO.Path]::GetFileName($override) -ine 'node.exe') {
            throw 'NODE_EXE must be the full path to node.exe. Use $env:NODE_EXE = ''C:\path\to\node.exe'' and retry.'
        }
        $candidates = @($override)
    } else {
        $candidates = @(Get-Command node.exe -CommandType Application -All -ErrorAction SilentlyContinue |
            ForEach-Object Source)
        $candidates += @(foreach ($folder in @(
            "$env:ProgramFiles\nodejs",
            "${env:ProgramFiles(x86)}\nodejs",
            "$env:LOCALAPPDATA\Programs\nodejs",
            "$env:LOCALAPPDATA\Volta\bin",
            "$env:USERPROFILE\scoop\apps\nodejs\current",
            "$env:USERPROFILE\scoop\apps\nodejs-lts\current",
            $env:NVM_SYMLINK
        )) {
            if ($folder) { Join-Path $folder 'node.exe' }
        })
        if (Get-Command Get-AppxPackage -ErrorAction SilentlyContinue) {
            $packages = Get-AppxPackage -Name 'OpenAI.CodexPrimaryRuntime*' -ErrorAction SilentlyContinue |
                Sort-Object Version -Descending
            $candidates += @($packages | Where-Object InstallLocation |
                ForEach-Object { Join-Path $_.InstallLocation 'dependencies\node\bin\node.exe' })
        }
    }

    foreach ($candidate in ($candidates | Select-Object -Unique)) {
        try {
            if (!(Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
            $reply = & $candidate --version 2>$null
            if ($LASTEXITCODE -eq 0 -and " $reply " -match '\bv(\d+\.\d+\.\d+)\s') {
                $version = [version]$Matches[1]
                # Installed Vite 8 requires ^20.19.0 or >=22.12.0.
                if (($version.Major -eq 20 -and $version -ge [version]'20.19.0') -or
                    $version -ge [version]'22.12.0') {
                    Write-Host "Node.js v$version at $candidate"
                    return $candidate
                }
            }
        } catch {
            # A registered candidate can be inaccessible from this account.
        }
    }
    $requirement = 'Vite requires Node 20.19+ in the Node 20 line or Node 22.12+.'
    $correction = 'Set $env:NODE_EXE = ''C:\path\to\node.exe'' to an existing compatible installation and retry.'
    if ($override) { throw "NODE_EXE does not point to a runnable compatible node.exe. $requirement $correction" }
    throw "No runnable compatible node.exe found on PATH, in common install locations, or in the registered bundled runtime. $requirement $correction"
}


function Records { @(Get-CimInstance Win32_Process -Property ProcessId,ParentProcessId,CommandLine,CreationDate,Name,ExecutablePath) }

function Listener([int]$Port) {
    $lines = netstat.exe -ano -p tcp
    if ($LASTEXITCODE) { throw 'Could not enumerate TCP listeners.' }
    @($lines | ForEach-Object {
        if ($_ -match "^\s*TCP\s+\S+:${Port}\s+\S+\s+LISTENING\s+(\d+)\s*$") { [int]$Matches[1] }
    } | Sort-Object -Unique)
}

function StatePath($Name) { Join-Path $runtime "$Name.json" }

function Owned($Name, $Processes) {
    $path = StatePath $Name
    if (!(Test-Path -LiteralPath $path)) { return }
    $state = Get-Content -Raw -LiteralPath $path | ConvertFrom-Json
    $owner = $Processes | Where-Object ProcessId -eq $state.pid
    if ($owner -and $owner.CreationDate -and $owner.CommandLine -and $state.marker -and $owner.CreationDate.ToUniversalTime().Ticks -eq [long]$state.created -and
        $owner.CommandLine.Contains($state.marker) -and $owner.CommandLine.Contains('lumen_process.py')) { $state }
}

function Family([int]$OwnerId, $Processes) {
    $ids = [Collections.Generic.HashSet[int]]::new()
    [void]$ids.Add($OwnerId)
    do {
        $size = $ids.Count
        foreach ($proc in $Processes) {
            if ($ids.Contains([int]$proc.ParentProcessId)) { [void]$ids.Add([int]$proc.ProcessId) }
        }
    } while ($ids.Count -ne $size)
    return $ids
}

function Request([string]$Url, [string]$Method='GET', [string]$Token='', [switch]$Stream, [int]$Timeout = 8) {
    $handler = [Net.Http.HttpClientHandler]::new()
    $handler.UseProxy = $false
    $client = [Net.Http.HttpClient]::new($handler)
    $client.Timeout = [TimeSpan]::FromSeconds($Timeout)
    try {
        $request = [Net.Http.HttpRequestMessage]::new([Net.Http.HttpMethod]::new($Method),$Url)
        if ($Token) { $request.Headers.Authorization = [Net.Http.Headers.AuthenticationHeaderValue]::new('Bearer',$Token) }
        $completion = if ($Stream) { [Net.Http.HttpCompletionOption]::ResponseHeadersRead } else { [Net.Http.HttpCompletionOption]::ResponseContentRead }
        $response = $client.SendAsync($request,$completion).GetAwaiter().GetResult()
        try {
            $body = if (!$Stream -and $response.Content.Headers.ContentType.MediaType -ne 'image/jpeg') {
                $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
            }
            [pscustomobject]@{ Code=[int]$response.StatusCode; Type=[string]$response.Content.Headers.ContentType; Body=$body }
        } finally { $response.Dispose(); $request.Dispose() }
    } finally { $client.Dispose() }
}

function Acquisition {
    $auth = Request "$api/auth/demo-session" 'POST'
    if ($auth.Code -ne 200) { throw "Local demo authentication returned HTTP $($auth.Code)." }
    $token = ($auth.Body | ConvertFrom-Json).access_token
    if (!$token) { throw 'Local demo token unavailable.' }
    $latest = Request "$api/api/image-acquisitions/latest" 'GET' $token
    if ($latest.Code -ne 200) { throw "Acquisition API returned HTTP $($latest.Code)." }
    [pscustomobject]@{ Token=$token; Measurement=($latest.Body | ConvertFrom-Json).measurement }
}

function Healthy($Name) {
    try {
        switch ($Name) {
            'receiver' {
                $r = Request 'http://127.0.0.1:8002/openapi.json'
                return ($r.Code -eq 200 -and $r.Body.Contains('LUMEN Independent Monitoring') -and $r.Body.Contains('/api/acquisition/image'))
            }
            'led' {
                $r = Request "http://${ledHost}:8010/led-status"
                return ($r.Code -eq 200 -and ($r.Body | ConvertFrom-Json).status -in @('healthy','warning','fault','unknown'))
            }
            'backend' {
                $null = Acquisition
                $auth = Request "$api/auth/forecast-presentation-session" 'POST'
                if ($auth.Code -ne 200) { return $false }
                $token = ($auth.Body | ConvertFrom-Json).access_token
                return ($token -and (Request "$api/api/forecast-inference/catalogue" 'GET' $token).Code -eq 200)
            }
            'frontend' {
                $r = Request "$ui/src/components/original/CitySouthMonitoring.jsx"
                return ($r.Code -eq 200 -and $r.Body.Contains('Recent Acquisitions') -and (Request "$ui/").Code -eq 200)
            }
        }
    } catch { return $false }
}

function SyncProcesses($Processes) {
    @($Processes | Where-Object {
        $_.Name -eq 'python.exe' -and $_.CommandLine -match '(?i)(?:^|\s)-m\s+scripts\.stage2f_sync(?:\s|$)'
    })
}

function WaitReady($Name, $State) {
    $until = [datetime]::UtcNow.AddSeconds(100)
    do {
        $all = Records
        if (!(Owned $Name $all)) { throw "$Name exited. See $runtime." }
        $family = @(Family $State.pid $all)
        if ($Name -eq 'sync') {
            $workers = @(SyncProcesses $all | Where-Object { $_.ProcessId -in $family })
            if ($workers.Count) { Start-Sleep -Seconds 2; if (Owned $Name (Records)) { return } }
        } else {
            $owners = @(Listener $ports[$Name])
            if (@($owners | Where-Object { $_ -notin $family }).Count) { throw "$Name port was taken by another process." }
            if ($owners.Count -and (Healthy $Name)) { return }
        }
        Start-Sleep -Seconds 1
    } while ([datetime]::UtcNow -lt $until)
    throw "$Name readiness timed out. See $runtime."
}

function StopOwned($Name) {
    $state = Owned $Name (Records)
    if (!$state) { Write-Host "$Name has no active launcher-owned process."; return }
    New-Item -ItemType File -Path $state.marker -Force | Out-Null
    $deadline = [datetime]::UtcNow.AddSeconds(50)
    while ((Owned $Name (Records)) -and [datetime]::UtcNow -lt $deadline) { Start-Sleep -Milliseconds 500 }
    if (Owned $Name (Records)) { throw "$Name did not exit. See $runtime; other processes were left alone." }
    Remove-Item -LiteralPath (StatePath $Name),$state.marker -ErrorAction SilentlyContinue
    Write-Host "$Name stopped."
}

function StartManaged($Name, $Directory, [string[]]$Command) {
    $id = [guid]::NewGuid().ToString('N')
    $marker = Join-Path $runtime "$Name-$id.stop"
    $supervisor = Join-Path $root 'lumen_process.py'
    $arguments = @('-B', $supervisor, $marker) + $Command
    $quoted = ($arguments | ForEach-Object { '"' + $_ + '"' }) -join ' '
    $proc = Start-Process -FilePath $python -ArgumentList $quoted -WorkingDirectory $Directory -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtime "$Name-$id.out.log") -RedirectStandardError (Join-Path $runtime "$Name-$id.err.log")
    $identity = Get-CimInstance Win32_Process -Filter "ProcessId=$($proc.Id)"
    if (!$identity -or !$identity.CommandLine -or !$identity.CreationDate -or !$identity.CommandLine.Contains($marker)) { throw "$Name supervisor failed to start. See $runtime." }
    $state = @{ pid=$proc.Id; created=$identity.CreationDate.ToUniversalTime().Ticks.ToString(); marker=$marker }
    $temporary = Join-Path $runtime "$Name-$id.json"
    $state | ConvertTo-Json | Set-Content -LiteralPath $temporary
    Move-Item -LiteralPath $temporary -Destination (StatePath $Name) -Force
    $state
}

function Database {
    $service = @(Get-Service '*postgres*' | Where-Object Name -match '19')
    Write-Host ('PostgreSQL service: ' + (($service | ForEach-Object { "$($_.Name) $($_.Status)" }) -join ', '))
    if (!($service | Where-Object Status -eq Running)) { throw 'Start the existing PostgreSQL 19 service, then retry.' }
    $previous = $env:PYTHONPATH
    Push-Location $backend
    try {
        $env:PYTHONPATH = $backend
        & $syncPython -B (Join-Path $root 'check_lumen_database.py')
        if ($LASTEXITCODE) { throw 'Database preflight failed.' }
    } finally { Pop-Location; $env:PYTHONPATH = $previous }
}

function Network {
    $config = Join-Path $hardware 'ESP32CAM/meter_camera_push_stream/camera_config.h'
    $match = [regex]::Match([IO.File]::ReadAllText($config),'(?m)^\s*#define\s+UPLOAD_URL\s+"(http://[0-9.]+:8002/[^"\s]+)"')
    if (!$match.Success) { throw 'Could not read camera upload destination from the private configuration.' }
    $target = [uri]$match.Groups[1].Value
    $addresses = @([Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object OperationalStatus -eq Up | ForEach-Object { $_.GetIPProperties().UnicastAddresses } | ForEach-Object { $_.Address.IPAddressToString })
    try {
        $wifi = @(netsh.exe wlan show interfaces 2>$null | Select-String '^\s*SSID\s*:\s*(.+)$' | ForEach-Object { $_.Matches[0].Groups[1].Value.Trim() })
    } catch { $wifi = @() }
    Write-Host "Hardware network: Leo | Laptop $ledHost | Camera $CameraHost | ESP32-S3 192.168.1.246."
    if ($target.Host -ne $ledHost -or $ledHost -notin $addresses -or ($wifi.Count -and 'Leo' -notin $wifi)) {
        Write-Warning 'Expected Leo hardware network or camera upload binding unavailable. Historical forecasting can run without the physical services.'
        return $false
    }
    if (!$wifi.Count) { Write-Warning 'Windows did not report a Wi-Fi SSID. Using the verified local LAN IPv4 binding.' }
    if ($CameraHost -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' -or $CameraHost -notmatch '^\d+\.\d+\.\d+\.\d+$' -or !([ipaddress]::TryParse($CameraHost,[ref]([ipaddress]$null)))) {
        throw 'CameraHost must be the verified private IPv4 address.'
    }
    try {
        $camera = Request "http://${CameraHost}:81/stream" 'GET' '' -Stream
        Write-Host "Camera at ${CameraHost}:81 reachable (HTTP $($camera.Code)); verify this address if the camera moved."
        return $true
    } catch {
        Write-Warning "Camera at ${CameraHost}:81 unreachable. Check power, Wi-Fi and its current IP; rerun with -CameraHost if changed."
        return $false
    }
}

function Existing($Name) {
    $all = Records
    $state = Owned $Name $all
    if ($state) {
        WaitReady $Name $state
        Write-Host "$Name already running (launcher-owned)."
        return $true
    }
    $ids = if ($Name -eq 'sync') { @((SyncProcesses $all).ProcessId | Where-Object { $_ }) } else { @(Listener $ports[$Name]) }
    if (!@($ids).Count) { return $false }
    foreach ($id in $ids) {
        $proc = $all | Where-Object ProcessId -eq $id | Select-Object -First 1
        $command = if ($proc.CommandLine -and $proc.CommandLine -notmatch '(?i)password|secret|token|key|://[^ /]+@') { $proc.CommandLine } else { '(unavailable or redacted)' }
        Write-Warning "$Name external PID $id; executable $($proc.ExecutablePath); command $command."
    }
    throw "$Name is occupied by an external process. Close the matching service in its original terminal, then retry. The launcher left it running."
}

function ForecastReady {
    $query = "$api/api/forecast-inference/historical?issue=2024-05-30T06%3A00%3A00&horizon=day&variant=primary&station_name=Waverley%20132_11kV"
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        $auth = Request "$api/auth/forecast-presentation-session" 'POST'
        if ($auth.Code -ne 200) { throw "Presentation authentication failed (HTTP $($auth.Code))." }
        $token = ($auth.Body | ConvertFrom-Json).access_token
        $r = Request $query 'GET' $token -Timeout 45
        if ($r.Code -eq 200) {
            $result = $r.Body | ConvertFrom-Json
            if ($result.model_version -ne 'stage4a' -or $result.stations[0].station_name -ne 'Waverley 132_11kV' -or
                !$result.stations[0].eligible -or @($result.target_timestamps).Count -ne 96) {
                throw 'Forecast smoke test returned unexpected station coverage, horizon or model version.'
            }
            Write-Host "Forecasting ready: $($result.model), 96 historical targets (one smoke test)."
            return
        }
        if ($r.Code -notin @(502,503,504) -or $attempt -eq 3) { throw "Forecast readiness failed (HTTP $($r.Code)). See $runtime." }
        Write-Warning "Forecast initialization returned HTTP $($r.Code). Retrying after 3 seconds."
        Start-Sleep -Seconds 3
    }
}

function ShowStatus {
    try { Database } catch { Write-Warning $_.Exception.Message }
    $all = Records
    $ready = @{}
    foreach ($name in $order) {
        $state = Owned $name $all
        $ownership = if ($state) { "launcher supervisor PID $($state.pid)" } else { 'no launcher-owned process' }
        if ($name -eq 'sync') {
            $workers = @(SyncProcesses $all)
            Write-Host "sync: $ownership; observed worker PID(s): $($workers.ProcessId -join ', '). Process presence alone does not confirm replication."
            continue
        }
        $ids = @(Listener $ports[$name])
        $ready[$name] = $ids.Count -and (Healthy $name)
        $reachable = if ($ready[$name]) { 'LUMEN probe passed' } else { 'LUMEN probe unavailable' }
        Write-Host "${name}: $ownership; listener PID(s): $($ids -join ', '); $reachable."
    }
    $physical = $false
    try { $physical = Network } catch { Write-Warning $_.Exception.Message }
    if ($ready.backend -and $ready.frontend) {
        if ($physical -and $ready.receiver -and $ready.led) { Write-Host 'Core application reachable; physical services reachable.' }
        else { Write-Host 'Core application reachable (degraded: physical services unavailable).' }
        Write-Host 'Forecast catalogue available; inference smoke test runs at startup.'
    } else { Write-Host 'Core application unavailable.' }
    if (Healthy 'led') {
        $health = (Request "http://${ledHost}:8010/led-status").Body | ConvertFrom-Json
        Write-Host "City South acquisition: $($health.status) $($health.reason)"
    }
    try {
        $data = Acquisition
        if ($data.Measurement) {
            $received = [datetimeoffset]$data.Measurement.server_received_utc
            $seconds = [math]::Max(0,[math]::Round(([datetimeoffset]::UtcNow - $received).TotalSeconds))
            $activity = if ($seconds -lt 20) { 'recent accepted acquisition' } else { 'accepted acquisitions stale' }
            Write-Host "Last accepted acquisition: $($received.ToString('o')) ($seconds s ago; $activity)."
            $image = Request "$api/api/image-acquisitions/$($data.Measurement.acquisition_id)/image" 'GET' $data.Token -Stream
            Write-Host "Authenticated saved JPEG: HTTP $($image.Code) $($image.Type)."
        } else { Write-Host 'No accepted acquisitions available.' }
        $preview = Request "$api/api/image-acquisitions/preview" 'GET' $data.Token -Stream
        if ($preview.Code -eq 200 -and $preview.Type -like 'multipart/x-mixed-replace*') {
            Write-Host 'MJPEG preview: authenticated multipart stream reachable (headers only).'
        } else { Write-Host "MJPEG preview: unavailable or in use (HTTP $($preview.Code))." }
    } catch { Write-Warning 'Could not complete the authenticated acquisition and preview probes.' }
}

Add-Type -AssemblyName System.Net.Http
if ($Action -eq 'status') { ShowStatus; return }

New-Item -ItemType Directory -Path $runtime -Force | Out-Null
try {
    $lock = [IO.File]::Open((Join-Path $runtime 'launcher.lock'),'OpenOrCreate','ReadWrite','None')
} catch { throw 'Another LUMEN start or stop operation is in progress.' }
try {
    if ($Action -eq 'stop') {
        $failed = $false
        foreach ($name in @('frontend','led','backend','sync','receiver')) {
            try { StopOwned $name } catch { Write-Warning $_.Exception.Message; $failed = $true }
        }
        Write-Host 'PostgreSQL and externally started services were left running.'
        if ($failed) { throw 'One or more managed processes did not stop.' }
        return
    }

    Database
    $physical = Network
    $plan = if ($physical) { $order } else { @($order | Where-Object { $_ -in @("backend","frontend") }) }
    $vite = Join-Path $frontend 'node_modules/vite/bin/vite.js'
    $previewScript = Join-Path $stage2e 'start_lumen_preview.ps1'
    $previewHeader = Join-Path $hardware 'ESP32CAM/meter_camera_push_stream/stream_config.h'
    foreach ($required in @($python,$syncPython,$ocrPython,$vite,$previewScript,$previewHeader,$evidence,(Join-Path $stage2e 'run.py'))) {
        if (!(Test-Path -LiteralPath $required)) { throw "Required path not found: $required" }
    }
    if (![regex]::IsMatch([IO.File]::ReadAllText($previewHeader),'(?m)^\s*#define\s+STREAM_PREVIEW_KEY\s+"[0-9a-f]{48}"')) {
        throw 'The private preview header does not contain a valid key.'
    }
    $running = @{}
    foreach ($name in $plan) { $running[$name] = Existing $name }
    $node = if (!$running.frontend) { Resolve-LumenNode }
    $launch = @{
        receiver=@($ocrPython,'-B','-u',(Join-Path $stage2e 'run.py'))
        sync=@($syncPython,'-B','-u','-m','scripts.stage2f_sync','--evidence',$evidence,'--follow')
        backend=@((Join-Path $PSHOME 'powershell.exe'),'-NoProfile','-ExecutionPolicy','Bypass','-File',$previewScript,'-CameraHost',$CameraHost)
        led=@($syncPython,'-B','-m','uvicorn','led_status_service:app','--host',$ledHost,'--port','8010')
        frontend=@($node,$vite,'--host','127.0.0.1','--port','5173','--strictPort')
    }
    if (!(Test-Path -LiteralPath $launch.backend[0])) { $launch.backend[0] = (Get-Command powershell.exe -CommandType Application).Source }
    $folders = @{ receiver=$hardware; sync=$backend; backend=$backend; led=$backend; frontend=$frontend }
    $previous = @{}
    $settings = @{
        LUMEN_PUSH_EVIDENCE=$evidence; LUMEN_BACKEND=$backend;
        LUMEN_PRESENTATION_MODE='true'; LUMEN_FORECAST_STAGE4='true';
        VITE_API_BASE_URL=$api; VITE_DEMO_MODE='true';
        LUMEN_CAMERA_KEY=$null; LUMEN_CAMERA_ID=$null; PYTHONPATH=$null; PYTHONUNBUFFERED='1'
    }
    foreach ($setting in $settings.Keys) { $previous[$setting] = [Environment]::GetEnvironmentVariable($setting,'Process') }
    $started = [Collections.Generic.List[string]]::new()
    try {
        foreach ($setting in $settings.Keys) { [Environment]::SetEnvironmentVariable($setting,$settings[$setting],'Process') }
        foreach ($name in $plan) {
            if ($running[$name]) { continue }
            $state = StartManaged $name $folders[$name] $launch[$name]
            $started.Add($name)
            WaitReady $name $state
            Write-Host "$name ready."
        }
        ForecastReady
        if ($physical) { Write-Host "LUMEN core ready at $ui. Check Status for acquisition health. Logs: $runtime" }
        else { Write-Host "LUMEN core ready at $ui (degraded: physical acquisition unavailable). Logs: $runtime" }
        if (!$NoBrowser) { Start-Process "$ui/" }
    } catch {
        for ($index=$started.Count-1; $index -ge 0; $index--) {
            try { StopOwned $started[$index] } catch { Write-Warning $_.Exception.Message }
        }
        throw
    } finally {
        foreach ($setting in $settings.Keys) { [Environment]::SetEnvironmentVariable($setting,$previous[$setting],'Process') }
    }
} finally { $lock.Dispose() }
