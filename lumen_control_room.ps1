Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()

$form = New-Object Windows.Forms.Form
$form.Text = 'LUMEN Control Room'
$form.ClientSize = New-Object Drawing.Size(760,490)
$form.MinimumSize = New-Object Drawing.Size(680,430)
$form.StartPosition = 'CenterScreen'
$form.BackColor = [Drawing.ColorTranslator]::FromHtml('#101B2C')
$form.ForeColor = [Drawing.Color]::WhiteSmoke
$form.Font = New-Object Drawing.Font('Segoe UI',10)

$title = New-Object Windows.Forms.Label
$title.Text = 'LUMEN  |  Control Room'
$title.Font = New-Object Drawing.Font('Segoe UI',19,[Drawing.FontStyle]::Bold)
$title.Location = New-Object Drawing.Point(18,12)
$title.AutoSize = $true
$form.Controls.Add($title)

$network = New-Object Windows.Forms.Label
$network.Text = 'Leo  |  Laptop 192.168.1.140  |  Camera .178  |  ESP32-S3 .246'
$network.Location = New-Object Drawing.Point(20,51)
$network.AutoSize = $true
$form.Controls.Add($network)

$state = New-Object Windows.Forms.Label
$state.Location = New-Object Drawing.Point(20,82)
$state.AutoSize = $true
$state.ForeColor = [Drawing.ColorTranslator]::FromHtml('#65D8B0')
$state.Text = 'Checking service status'
$form.Controls.Add($state)

$transcript = New-Object Windows.Forms.TextBox
$transcript.Multiline = $true
$transcript.ReadOnly = $true
$transcript.WordWrap = $false
$transcript.ScrollBars = 'Both'
$transcript.Location = New-Object Drawing.Point(20,154)
$transcript.Size = New-Object Drawing.Size(720,316)
$transcript.Anchor = 'Top,Bottom,Left,Right'
$transcript.BackColor = [Drawing.ColorTranslator]::FromHtml('#142235')
$transcript.ForeColor = [Drawing.Color]::WhiteSmoke
$form.Controls.Add($transcript)

$runtime = Join-Path $env:LOCALAPPDATA 'LUMEN/stage2k'
$shell = Join-Path $PSHOME 'powershell.exe'
$script:operation = $null
$timer = New-Object Windows.Forms.Timer
$timer.Interval = 500

function Invoke-Lifecycle([string]$Action) {
    if ($script:operation) { return }
    $file = Join-Path $PSScriptRoot "$($Action)_lumen.ps1"
    $prefix = Join-Path ([IO.Path]::GetTempPath()) ("lumen-gui-" + [guid]::NewGuid().ToString('N'))
    $stdout = "$prefix.out"
    $stderr = "$prefix.err"
    try {
        $args = @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + $file + '"'))
        $process = Start-Process $shell -ArgumentList $args -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
        $script:operation = @{ Action=$Action; Process=$process; Out=$stdout; Err=$stderr }
        foreach ($button in $buttons.Values) { $button.Enabled = $false }
        $state.Text = "Running $Action..."
        $transcript.Clear()
        $timer.Start()
    } catch { $state.Text = 'Could not launch lifecycle script'; $transcript.Text = $_.Exception.Message }
}

$buttons = [ordered]@{}
$labels = [ordered]@{ start='Start LUMEN'; stop='Stop System'; open='Open Dashboard'; status='Refresh Status'; logs='View Logs' }
$x = 20
foreach ($action in $labels.Keys) {
    $button = New-Object Windows.Forms.Button
    $button.Text = $labels[$action]
    $button.Tag = $action
    $button.Location = New-Object Drawing.Point($x,112)
    $button.Size = New-Object Drawing.Size(121,32)
    $button.FlatStyle = 'Flat'
    $button.BackColor = [Drawing.ColorTranslator]::FromHtml('#1D4649')
    $button.Add_Click({
        param($sender,$eventArgs)
        switch ($sender.Tag) {
            'open' { Start-Process 'http://127.0.0.1:5173/' }
            'logs' { if (Test-Path -LiteralPath $runtime) { Invoke-Item -LiteralPath $runtime } else { $state.Text = 'Logs are created when LUMEN starts' } }
            default { Invoke-Lifecycle $sender.Tag }
        }
    })
    $buttons[$action] = $button
    $form.Controls.Add($button)
    $x += 128
}

$timer.Add_Tick({
    $job = $script:operation
    if (!$job) { return }
    $out = if (Test-Path -LiteralPath $job.Out) { Get-Content -LiteralPath $job.Out -Raw -ErrorAction SilentlyContinue }
    $err = if (Test-Path -LiteralPath $job.Err) { Get-Content -LiteralPath $job.Err -Raw -ErrorAction SilentlyContinue }
    $message = "$out$err"
    if ($transcript.Text -ne $message) {
        $transcript.Text = $message
        $transcript.SelectionStart = $transcript.TextLength
        $transcript.ScrollToCaret()
    }
    $job.Process.Refresh()
    if (!$job.Process.HasExited) { return }
    $job.Process.WaitForExit()
    $timer.Stop()
    $state.Text = if ($job.Process.ExitCode -ne 0) { "$($job.Action) failed - see details below" }
        elseif ($job.Action -eq 'start' -and $message -match 'degraded:') { 'Ready - historical forecasting only' }
        elseif ($job.Action -eq 'start') { 'Core ready - check acquisition health below' }
        elseif ($job.Action -eq 'stop') { 'Launcher-owned services stopped' }
        elseif ($message -match 'Core application reachable \(degraded:') { 'Core reachable - physical services unavailable' }
        elseif ($message -match 'Core application reachable;') { 'Core and physical services reachable' }
        elseif ($message -match 'Core application unavailable') { 'Core unavailable - check service states below' }
        else { 'Service status updated' }
    $job.Process.Dispose()
    Remove-Item -LiteralPath $job.Out,$job.Err -ErrorAction SilentlyContinue
    $script:operation = $null
    foreach ($button in $buttons.Values) { $button.Enabled = $true }
})
$form.Add_Shown({ Invoke-Lifecycle 'status' })
[void]$form.ShowDialog()
$timer.Dispose()
$form.Dispose()
