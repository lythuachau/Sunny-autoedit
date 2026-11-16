param(
    [Parameter(Mandatory=$true)][string]$ConfigPath,
    [switch]$VerifyOnly,
    [switch]$StartNow,
    [ValidateRange(30,3600)][int]$IntervalSeconds = 60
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
$taskName = 'SunnyTool Host Recovery'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$arguments = '-E -B "' + $script + '" --config "' + $configFile + '" --watch --interval ' + $IntervalSeconds
$action = New-ScheduledTaskAction -Execute $python -Argument $arguments -WorkingDirectory $workspace
$principal = New-ScheduledTaskPrincipal -UserId $identity.User.Value -LogonType Interactive -RunLevel Limited
$logon = New-ScheduledTaskTrigger -AtLogOn -User $identity.User.Value
$logon.Delay = 'PT15S'
$retry = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 2)
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Priority 7
$definition = New-ScheduledTask -Action $action -Principal $principal -Trigger @($logon,$retry) -Settings $settings -Description 'SunnyTool: recover Docker web, HTTPS, Content and Editor; preserve healthy services.'
if ($VerifyOnly) {
    [pscustomobject]@{
        TaskName=$taskName; User=$identity.Name; Target=$python; Arguments=$arguments
        IntervalSeconds=$IntervalSeconds; ExecutionTimeLimit=$settings.ExecutionTimeLimit
        MultipleInstances=$settings.MultipleInstances; RunLevel=$principal.RunLevel
    } | ConvertTo-Json
    return
}

$existing = Get-ScheduledTask -TaskName $taskName -TaskPath '\' -ErrorAction SilentlyContinue
if ($existing) {
    if (@($existing.Actions).Count -ne 1 -or $existing.Actions.Execute -ine $python -or $existing.Actions.Arguments.IndexOf($script,[StringComparison]::OrdinalIgnoreCase) -lt 0 -or $existing.Principal.UserId -notin @($identity.User.Value,$identity.Name)) {
        throw 'The existing recovery task is not owned by this installation; preserved.'
    }
}
$backupPath = Join-Path (Split-Path -Parent $configFile) ('rollback\recovery-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [Guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $backupPath | Out-Null
$backup = (Resolve-Path -LiteralPath $backupPath).Path
if ($existing) {
    Export-ScheduledTask -TaskName $taskName -TaskPath '\' | Set-Content -LiteralPath (Join-Path $backup 'previous-task.xml') -Encoding UTF8
}
Register-ScheduledTask -TaskName $taskName -TaskPath '\' -InputObject $definition -Force -ErrorAction Stop | Out-Null
$registered = Get-ScheduledTask -TaskName $taskName -TaskPath '\' -ErrorAction Stop
if ($registered.Actions.Execute -ine $python -or $registered.Actions.Arguments -cne $arguments -or $registered.Settings.ExecutionTimeLimit -ne 'PT0S' -or [int]$registered.Settings.MultipleInstances -ne 2) {
    throw "Recovery task verification failed; rollback files: $backup"
}
$startup = [Environment]::GetFolderPath('Startup')
if ($startup) {
    $startup = [IO.Path]::GetFullPath($startup)
    foreach ($name in @('SunnyTool Host.lnk','SunnyTool Content.lnk','SunnyTool Portal.lnk')) {
        $path = Join-Path $startup $name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { continue }
        $source = (Resolve-Path -LiteralPath $path).Path
        $destination = [IO.Path]::GetFullPath((Join-Path $backup $name))
        if ((Split-Path -Parent $source) -ine $startup -or (Split-Path -Parent $destination) -ine $backup) {
            throw 'Startup shortcut backup escaped its expected directories.'
        }
        Move-Item -LiteralPath $source -Destination $destination
    }
}
if ($StartNow) { Start-ScheduledTask -TaskName $taskName -TaskPath '\' }
[pscustomobject]@{
    TaskName=$taskName; State=(Get-ScheduledTask -TaskName $taskName -TaskPath '\').State
    Backup=$backup; IntervalSeconds=$IntervalSeconds; User=$identity.Name
} | ConvertTo-Json
