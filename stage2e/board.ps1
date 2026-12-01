param(
    [Parameter(Mandatory)][ValidateSet('List','Compile','Upload','Monitor')]$Action,
    [ValidateSet('Display','Camera')]$Board, [string]$Port
)
$ErrorActionPreference = 'Stop'
$cli = (Get-Command arduino-cli -ErrorAction SilentlyContinue).Source
if (!$cli) { $cli = "$env:ProgramFiles\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe" }
$config = @('--config-file', "$env:USERPROFILE\.arduinoIDE\arduino-cli.yaml")
if ($Action -eq 'List') {
    [System.IO.Ports.SerialPort]::GetPortNames()
    & $cli @config board list
    exit $LASTEXITCODE
}
if (!$Board) { throw 'Select -Board Display or Camera' }
$root = Split-Path $PSScriptRoot
if ($Board -eq 'Camera') {
    $sketch = Join-Path $root 'ESP32CAM\meter_camera_push'
    $fqbn = 'esp32:esp32:esp32cam:CPUFreq=240,FlashFreq=80,FlashMode=qio,PartitionScheme=huge_app,EraseFlash=none'
} else {
    $sketch = Join-Path $root 'ESP32S3_LCD\meter_display_independent'
    $fqbn = 'esp32:esp32:esp32s3'
}
if ($Action -ne 'Compile' -and $Port -notin [System.IO.Ports.SerialPort]::GetPortNames()) {
    throw 'Specify the verified, connected -Port'
}
if ($Action -eq 'Monitor') {
    & $cli @config monitor -p $Port --config baudrate=115200
} elseif ($Action -eq 'Upload') {
    if ($Board -eq 'Camera' -and !(Test-Path "$sketch\camera_config.h")) { throw 'Prepare camera_config.h first' }
    & $cli @config compile -j 2 --fqbn $fqbn --upload --port $Port $sketch
} else {
    & $cli @config compile -j 2 --fqbn $fqbn $sketch
}
exit $LASTEXITCODE
