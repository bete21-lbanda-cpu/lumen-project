param([string]$CameraHost = '192.168.1.178', [switch]$NoBrowser)
& (Join-Path $PSScriptRoot 'lumen_launcher.ps1') -Action 'status' -CameraHost $CameraHost -NoBrowser:$NoBrowser
