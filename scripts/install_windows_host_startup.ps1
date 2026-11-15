param(
    [Parameter(Mandatory=$true)][string]$ConfigPath,
    [switch]$VerifyOnly,
    [switch]$StartNow
)

$ErrorActionPreference = 'Stop'
$configFile = (Resolve-Path -LiteralPath $ConfigPath).Path
$config = Get-Content -LiteralPath $configFile -Raw | ConvertFrom-Json
if ($config.schema -ne 1) { throw 'Unsupported deployment configuration.' }
$workspace = (Resolve-Path -LiteralPath $config.workspace).Path
$python = Join-Path $workspace '.venv\Scripts\pythonw.exe'
$script = Join-Path $PSScriptRoot 'windows_host_startup.py'
foreach ($path in @($python, $script, (Join-Path $workspace 'work\SunnyTool-portal\compose.windows.yml'))) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing startup component: $path" }
}
$startup = [Environment]::GetFolderPath('Startup')
if (-not $startup) { throw 'Windows user Startup directory is unavailable.' }
$shortcutPath = Join-Path $startup 'SunnyTool Host.lnk'
$arguments = '-E -B "' + $script + '" --config "' + $configFile + '"'
if ($VerifyOnly) {
    [pscustomobject]@{ Shortcut=$shortcutPath; Target=$python; Arguments=$arguments } | ConvertTo-Json
    return
}
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $python
$shortcut.Arguments = $arguments
$shortcut.WorkingDirectory = $workspace
$shortcut.WindowStyle = 7
$shortcut.Description = 'SunnyTool: Docker web, Windows Content and local Editor'
$shortcut.Save()
$backup = Join-Path (Split-Path -Parent $configFile) ('rollback\startup-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $backup -Force | Out-Null
$backup = (Resolve-Path -LiteralPath $backup).Path
foreach ($name in @('SunnyTool Content.lnk','SunnyTool Portal.lnk')) {
    $path = Join-Path $startup $name
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { continue }
    $source = (Resolve-Path -LiteralPath $path).Path
    $destination = [IO.Path]::GetFullPath((Join-Path $backup $name))
    if ((Split-Path -Parent $source) -cne $startup -or (Split-Path -Parent $destination) -cne $backup) {
        throw 'Startup shortcut backup escaped its expected directories.'
    }
    Move-Item -LiteralPath $source -Destination $destination
}
Write-Output 'SunnyTool will start Docker web, native Content and local Editor after Windows sign-in.'
if ($StartNow) {
    Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $workspace -WindowStyle Hidden
}
