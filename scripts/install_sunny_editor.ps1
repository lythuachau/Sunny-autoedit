[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Archive,
    [Parameter(Mandatory = $true)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$ExpectedSha256,
    [string]$HomeDirectory = (Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'SunnyTool'),
    [switch]$VerifyOnly,
    [switch]$StageOnly,
    [switch]$SkipRegistration
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($StageOnly -and ($VerifyOnly -or $SkipRegistration)) {
    throw 'Use -StageOnly by itself to prepare the verified package without activating it.'
}
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Assert-ChildPath([string]$Root, [string]$Path) {
    $base = [IO.Path]::GetFullPath($Root).TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    $target = [IO.Path]::GetFullPath($Path)
    if (-not $target.StartsWith($base, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Installation path is outside the selected SunnyTool home.'
    }
    $current = $target
    while ($current) {
        if ((Test-Path -LiteralPath $current) -and ((Get-Item -LiteralPath $current -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Installation paths must not contain junctions or symbolic links.'
        }
        $parent = [IO.Path]::GetDirectoryName($current)
        if ($parent -eq $current) { break }
        $current = $parent
    }
    return $target
}

function Write-JsonAtomic([string]$Path, $Value) {
    $temporary = $Path + '.' + [Guid]::NewGuid().ToString('N') + '.tmp'
    [IO.File]::WriteAllText($temporary, ($Value | ConvertTo-Json -Depth 20), [Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $temporary -Destination $Path -Force
}

function Invoke-Python([string]$Executable, [string[]]$Arguments) {
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python validation failed (exit $LASTEXITCODE)." }
}

function Find-Python {
    $candidates = [Collections.Generic.List[string]]::new()
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) {
        foreach ($minor in @('3.14', '3.13', '3.12')) {
            try {
                $found = & $py.Source "-$minor" -E -c 'import sys; print(sys.executable)' 2>$null
                if ($LASTEXITCODE -eq 0 -and $found) { $candidates.Add(($found | Select-Object -Last 1)) }
            }
            catch { continue }
        }
    }
    foreach ($name in @('python.exe', 'python3.exe')) {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { $candidates.Add($command.Source) }
    }
    foreach ($candidate in ($candidates | Select-Object -Unique)) {
        try {
            $valid = & $candidate -E -c 'import sys; print((3,12) <= sys.version_info[:2] < (3,15))' 2>$null
            if ($LASTEXITCODE -eq 0 -and $valid -eq 'True') { return $candidate }
        }
        catch { continue }
    }
    throw 'Install official Python 3.12, 3.13 or 3.14 from https://www.python.org/downloads/windows/ with the Python launcher, then run this installer again. No Python executable was downloaded.'
}

function Assert-EditorPrerequisites {
    $missing = [Collections.Generic.List[string]]::new()
    foreach ($name in @('ffmpeg', 'ffprobe')) {
        $command = Get-Command ($name + '.exe') -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $command) { $missing.Add($name); continue }
        $process = $null
        try {
            $info = [Diagnostics.ProcessStartInfo]::new()
            $info.FileName = $command.Source
            $info.Arguments = '-version'
            $info.UseShellExecute = $false
            $info.CreateNoWindow = $true
            $info.RedirectStandardOutput = $true
            $info.RedirectStandardError = $true
            $process = [Diagnostics.Process]::Start($info)
            if (-not $process.WaitForExit(10000)) { $process.Kill(); throw 'Dependency version check timed out.' }
            if ($process.ExitCode -ne 0) { throw 'Dependency version check failed.' }
        }
        catch { $missing.Add($name) }
        finally { if ($process) { $process.Dispose() } }
    }
    if ($missing.Count) {
        throw ('Required runnable dependencies missing: ' + ($missing -join ', ') + '. Provision FFmpeg (ffmpeg and ffprobe) from a Windows build publisher linked by https://ffmpeg.org/download.html; verify release integrity, add it to PATH, open a new terminal, and rerun this installer. Git and GitHub CLI are not required. No dependency executable was downloaded or installed.')
    }
    Write-Warning 'CapCut is separate: this installer does not install it. Check the existing CapCut setup flow on this PC when needed.'
}

function Get-EditorHealth {
    try {
        $response = Invoke-RestMethod -Uri 'http://127.0.0.1:8782/api/health' -TimeoutSec 2 -MaximumRedirection 0
        if ($response.application -ne 'SunnyTool' -or $response.runtime_schema -ne 1 -or $response.mode -ne 'editor-local' -or $response.local_execution -ne $true) {
            throw 'Unexpected service on port 8782.'
        }
        return $response
    }
    catch { return $null }
}

function Get-OwnedEditorProcess([string]$Executable, [string]$Workspace, [string]$EditorHome, [string]$Instance, [int]$RedirectorPid) {
    Push-Location -LiteralPath $Workspace
    try {
        $receiptJson = & $Executable -E -B -c 'import json,sys; from pathlib import Path; from sunny_workstation.local_editor import owned_child_receipt; print(json.dumps(owned_child_receipt(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]))))' $EditorHome $Instance $RedirectorPid 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $receiptJson -or $receiptJson -eq 'null') { return $null }
        $receipt = $receiptJson | ConvertFrom-Json
        $process = [Diagnostics.Process]::GetProcessById($receipt.pid)
        $null = $process.Handle
        if ($process.StartTime.ToFileTimeUtc() -ne $receipt.process_created) { $process.Dispose(); return $null }
        return $process
    }
    catch { return $null }
    finally { Pop-Location }
}

$zipPath = (Resolve-Path -LiteralPath $Archive).Path
if ((Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash -ne $ExpectedSha256) {
    throw 'Archive SHA256 does not match the independently verified release digest.'
}
$homePath = [IO.Path]::GetFullPath($HomeDirectory)
if ($homePath.StartsWith('\\') -or ([IO.DriveInfo]::new([IO.Path]::GetPathRoot($homePath))).DriveType -eq [IO.DriveType]::Network) {
    throw 'Choose a local disk for SunnyTool home; network installation paths are not supported.'
}
$versionsPath = Assert-ChildPath $homePath (Join-Path $homePath 'versions')
$zip = [IO.Compression.ZipFile]::OpenRead($zipPath)
$stage = $null
$lockStream = $null
$child = $null
$editorProcess = $null
$activated = $false
$oldActive = $null
$startupTaskName = 'SunnyToolLauncher-' + [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$startupDescription = 'SunnyTool user launcher: ' + $homePath
$oldStartupTask = $null
$startupChanged = $false
$startupFallback = $false
$oldDispatch = $null
$dispatchPath = Join-Path $homePath 'data\agent_jobs\server_active.json'
$dispatchArchived = $false
$activePath = Join-Path $homePath 'active.json'
try {
    $entries = @{}
    $totalLength = 0L
    foreach ($entry in $zip.Entries) {
        $name = $entry.FullName
        if ($name.EndsWith('/')) { throw 'Release archives must contain files only.' }
        if ($name -match '[\\:]|(^/)|(^|/)\.\.?(/|$)' -or $name -match '[\x00-\x1f]' -or $name -match '(^|/)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.|/|$)' -or $name -match '[. ](/|$)') {
            throw 'Release archive contains an unsafe path.'
        }
        if (($entry.ExternalAttributes -shr 16 -band 0xF000) -eq 0xA000 -or ($entry.ExternalAttributes -band 0x400)) {
            throw 'Release archive contains a symbolic link or reparse point.'
        }
        $totalLength += $entry.Length
        if ($entries.ContainsKey($name) -or $entry.Length -gt 50MB -or $totalLength -gt 500MB -or $entries.Count -ge 10000) { throw 'Duplicate or oversized release entry.' }
        $entries[$name] = $entry
    }
    if (-not $entries.ContainsKey('release.json')) { throw 'Editor release.json is missing.' }
    if ($entries['release.json'].Length -gt 2MB) { throw 'Release manifest is oversized.' }
    $reader = [IO.StreamReader]::new($entries['release.json'].Open())
    try { $manifest = $reader.ReadToEnd() | ConvertFrom-Json } finally { $reader.Dispose() }
    if ($manifest.kind -ne 'editor' -or $manifest.version -notmatch '^\d+\.\d+\.\d+$' -or $manifest.python_min -ne '3.12' -or $manifest.python_max_exclusive -ne '3.15') {
        throw 'Expected a versioned Editor release supporting Python 3.12 through 3.14.'
    }
    $hashes = @($manifest.files.PSObject.Properties)
    if ($hashes.Count -lt 1 -or $entries.Count -ne ($hashes.Count + 1)) { throw 'Release file inventory is incomplete.' }
    foreach ($property in $hashes) {
        if ($property.Name -eq 'release.json' -or -not $entries.ContainsKey($property.Name) -or $property.Value -notmatch '^[a-fA-F0-9]{64}$') { throw 'Invalid release file inventory.' }
        $stream = $entries[$property.Name].Open()
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $actual = ([BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-', '').ToLowerInvariant() }
        finally { $sha.Dispose(); $stream.Dispose() }
        if ($actual -ne $property.Value) { throw "Release file hash mismatch: $($property.Name)" }
    }
    foreach ($required in @('requirements.lock.txt', 'sunny_workstation/local_editor.py', 'core/jewelry/web_studio.py')) {
        if (-not $entries.ContainsKey($required)) { throw "Required Editor file missing: $required" }
    }
    $reader = [IO.StreamReader]::new($entries['requirements.lock.txt'].Open())
    try { $lockText = $reader.ReadToEnd() } finally { $reader.Dispose() }
    foreach ($line in ($lockText -split '\r?\n')) {
        if ($line.Trim() -and $line -notmatch '^\s*#' -and $line -notmatch '^[A-Za-z0-9][A-Za-z0-9_.-]*(\[[A-Za-z0-9_,.-]+\])?==[A-Za-z0-9][A-Za-z0-9_.+!-]*\s*$') {
            throw 'requirements.lock.txt must contain only exact package==version pins.'
        }
    }
    if ($VerifyOnly) {
        Write-Output "Verified Editor $($manifest.version): $($hashes.Count) file hashes; no installation changes."
        return
    }
    Assert-EditorPrerequisites
    $basePython = Find-Python
    New-Item -ItemType Directory -Path $homePath, $versionsPath -Force | Out-Null
    $lockStream = [IO.File]::Open((Join-Path $homePath 'install.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    if (-not $StageOnly) {
        $connection = [Net.Sockets.TcpClient]::new()
        try {
            $task = $connection.ConnectAsync('127.0.0.1', 8782)
            if ($task.Wait(500) -and $connection.Connected) { throw 'Port 8782 is in use. Close the local Editor normally before installing; no existing process was stopped.' }
        }
        catch [AggregateException] { }
        finally { $connection.Dispose() }
    }
    if (Test-Path -LiteralPath $activePath) { $oldActive = Get-Content -LiteralPath $activePath -Raw | ConvertFrom-Json }
    $directory = $manifest.version + '-' + $ExpectedSha256.Substring(0, 12).ToLowerInvariant()
    $destination = Assert-ChildPath $versionsPath (Join-Path $versionsPath $directory)
    $readyPath = Join-Path $destination '.sunny-install-ready.json'
    if (Test-Path -LiteralPath $readyPath) {
        $ready = Get-Content -LiteralPath $readyPath -Raw | ConvertFrom-Json
        if ($ready.sha256 -ne $ExpectedSha256 -or $ready.version -ne $manifest.version) { throw 'Existing installation digest or version does not match.' }
        foreach ($property in $hashes) {
            $existing = Assert-ChildPath $destination (Join-Path $destination $property.Name)
            if (-not (Test-Path -LiteralPath $existing -PathType Leaf) -or (Get-FileHash -LiteralPath $existing -Algorithm SHA256).Hash -ne $property.Value) { throw 'Existing installation was modified; preserve it and use a clean version directory.' }
        }
    }
    else {
        if (Test-Path -LiteralPath $destination) { $destination = Assert-ChildPath $versionsPath ($destination + '-' + [Guid]::NewGuid().ToString('N').Substring(0, 8)) }
        $stage = Assert-ChildPath $versionsPath (Join-Path $versionsPath ('.staging-' + [Guid]::NewGuid().ToString('N')))
        New-Item -ItemType Directory -Path $stage | Out-Null
        foreach ($entry in $zip.Entries) {
            $target = Assert-ChildPath $stage (Join-Path $stage $entry.FullName)
            New-Item -ItemType Directory -Path ([IO.Path]::GetDirectoryName($target)) -Force | Out-Null
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $target, $false)
        }
        Move-Item -LiteralPath $stage -Destination $destination
        $stage = $null
        Invoke-Python $basePython @('-E', '-m', 'venv', (Join-Path $destination '.venv'))
        $venvPython = Join-Path $destination '.venv\Scripts\python.exe'
        Invoke-Python $venvPython @('-E', '-m', 'pip', '--isolated', 'install', '--only-binary=:all:', '--index-url', 'https://pypi.org/simple', '-r', (Join-Path $destination 'requirements.lock.txt'))
    }
    $venvPython = Assert-ChildPath $destination (Join-Path $destination '.venv\Scripts\python.exe')
    Invoke-Python $venvPython @('-E', '-m', 'pip', 'check')
    Push-Location -LiteralPath $destination
    try { Invoke-Python $venvPython @('-E', '-B', '-c', 'import sys; from core.jewelry.web_studio import StudioWebServer; from core.jewelry.draft import mate_library; from sunny_workstation.local_editor import validate_uri; mate_library(); validate_uri(sys.argv[1]); print(sys.argv[2])', 'sunny-editor://open', 'Editor imports ready') }
    finally { Pop-Location }
    $readyPath = Join-Path $destination '.sunny-install-ready.json'
    Write-JsonAtomic $readyPath @{ sha256 = $ExpectedSha256; version = $manifest.version }
    if ($StageOnly) {
        Write-Output "Staged Editor $($manifest.version) at $destination. The current Editor and its startup settings are unchanged."
        return
    }
    $candidate = @{ workspace = $destination; python = $venvPython; version = $manifest.version }
    if ($oldActive) { Write-JsonAtomic (Join-Path $homePath 'previous-active.json') $oldActive }
    Write-JsonAtomic $activePath $candidate
    $activated = $true
    $dispatchPath = Assert-ChildPath $homePath $dispatchPath
    if (Test-Path -LiteralPath $dispatchPath) {
        $oldDispatch = Get-Content -LiteralPath $dispatchPath -Raw | ConvertFrom-Json
        Write-JsonAtomic (Join-Path $homePath 'previous-editor-dispatch.json') $oldDispatch
        Remove-Item -LiteralPath $dispatchPath
        $dispatchArchived = $true
    }
    $instance = [Guid]::NewGuid().ToString('N')
    $savedEnvironment = @{}
    $editorEnvironment = @{
        SUNNY_EDITOR_HOME = $homePath; SUNNY_STUDIO_MODE = 'editor-local'; SUNNY_STUDIO_STORE_ROOT = (Join-Path $homePath 'data\agent_jobs')
        DRAFT_AI_ARTIFACT_DIR = (Join-Path $homePath 'data'); SUNNY_SOURCE_CATALOG_ROOT = (Join-Path $homePath 'data\source_catalog')
        SUNNY_STUDIO_CONFIG_ROOT = (Join-Path $homePath 'config'); DRAFT_AI_CUSTOM_SFX_ROOT = (Join-Path $homePath 'data\sfx_library')
        SUNNY_MIX_REFERENCE = (Join-Path $homePath 'data\mix_reference.json')
        SUNNY_SERVER_INSTANCE = $instance; SUNNY_EDITOR_PORT = '8782'
    }
    foreach ($item in Get-ChildItem Env:) {
        if ($item.Name -match '^(SUNNY_|DRAFT_AI_|PYTHON)') { $savedEnvironment[$item.Name] = $item.Value; [Environment]::SetEnvironmentVariable($item.Name, $null, 'Process') }
    }
    try {
        foreach ($key in $editorEnvironment.Keys) { [Environment]::SetEnvironmentVariable($key, $editorEnvironment[$key], 'Process') }
        $child = Start-Process -FilePath $venvPython -ArgumentList @('-E', '-B', '-m', 'core.jewelry.web_studio', '--mode', 'editor-local', '--port', '8782') -WorkingDirectory $destination -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $homePath 'install-editor.stdout.log') -RedirectStandardError (Join-Path $homePath 'install-editor.stderr.log')
    }
    finally {
        foreach ($key in $editorEnvironment.Keys) { [Environment]::SetEnvironmentVariable($key, $null, 'Process') }
        foreach ($key in $savedEnvironment.Keys) { [Environment]::SetEnvironmentVariable($key, $savedEnvironment[$key], 'Process') }
    }
    $healthy = $false
    for ($attempt = 0; $attempt -lt 90; $attempt++) {
        Start-Sleep -Seconds 1
        $child.Refresh()
        if ($child.HasExited) { break }
        if (-not $editorProcess) { $editorProcess = Get-OwnedEditorProcess $venvPython $destination $homePath $instance $child.Id }
        $health = Get-EditorHealth
        if ($editorProcess -and $health -and $health.instance -eq $instance -and $health.version -eq $manifest.version -and $health.pid -eq $editorProcess.Id) { $healthy = $true; break }
    }
    if (-not $healthy) { throw 'Editor health check failed; active.json will be restored. Review the install-editor logs.' }
    $editorProcess.Kill()
    if (-not $editorProcess.WaitForExit(10000)) { throw 'Verified Editor health process has not stopped; inspect local install-editor logs.' }
    $editorProcess.Dispose()
    $editorProcess = $null
    if (-not $child.WaitForExit(10000)) { throw 'Installer-owned health process has not stopped; inspect local install-editor logs.' }
    $child = $null
    $launcherDirectory = Assert-ChildPath $homePath (Join-Path $homePath 'launcher')
    New-Item -ItemType Directory -Path $launcherDirectory -Force | Out-Null
    $wrapper = Join-Path $launcherDirectory 'sunny-editor.pyw'
    $wrapperText = @'
import json
import subprocess
import sys
from pathlib import Path

home = Path(__file__).resolve().parent.parent
try:
    arguments = sys.argv[1:]
    if arguments not in ([], ['--serve'], ['--uri', 'sunny-editor://open'], ['--uri', 'sunny-editor://update'], ['--uri', 'sunny-editor://connect']):
        raise ValueError('Unsupported SunnyTool launch arguments.')
    active = json.loads((home / 'active.json').read_text(encoding='utf-8-sig'))
    versions = (home / 'versions').resolve(strict=True)
    workspace = Path(active['workspace']).resolve(strict=True)
    python = Path(active['python']).resolve(strict=True)
    if workspace == versions or not workspace.is_relative_to(versions):
        raise ValueError('Invalid Editor workspace.')
    if python.parent != workspace / '.venv/Scripts' or python.name.lower() != 'python.exe':
        raise ValueError('Invalid Editor interpreter.')
    command = [str(python), '-E', '-B', '-m', 'sunny_workstation.local_editor', 'autostart' if arguments == ['--serve'] else 'open', '--home', str(home)]
    if arguments and arguments != ['--serve']:
        command += arguments
    with (home / 'bootstrap.log').open('a', encoding='utf-8') as log:
        result = subprocess.run(command, cwd=workspace, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW, check=False)
    raise SystemExit(result.returncode)
except Exception as error:
    with (home / 'bootstrap.log').open('a', encoding='utf-8') as log:
        log.write(str(error) + '\n')
    raise SystemExit(1)
'@
    [IO.File]::WriteAllText($wrapper, $wrapperText, [Text.UTF8Encoding]::new($false))
    $bootstrapPython = Assert-ChildPath $destination (Join-Path $destination '.venv\Scripts\pythonw.exe')
    if (-not (Test-Path -LiteralPath $bootstrapPython -PathType Leaf)) { throw 'The installed Python windowed executable is missing.' }
    if (-not $SkipRegistration) {
        $existingTask = Get-ScheduledTask -TaskName $startupTaskName -ErrorAction SilentlyContinue
        if ($existingTask) {
            if ($existingTask.Description -ne $startupDescription) { throw 'A different installation owns the SunnyToolLauncher task; it was preserved.' }
            $oldStartupTask = Export-ScheduledTask -TaskName $startupTaskName
        }
        $protocol = 'HKCU:\Software\Classes\sunny-editor'
        New-Item -Path "$protocol\shell\open\command" -Force | Out-Null
        Set-Item -Path $protocol -Value 'URL:SunnyTool local Editor'
        New-ItemProperty -Path $protocol -Name 'URL Protocol' -Value '' -PropertyType String -Force | Out-Null
        Set-Item -Path "$protocol\shell\open\command" -Value ('"{0}" -E -B "{1}" --uri "%1"' -f $bootstrapPython, $wrapper)
        $shell = New-Object -ComObject WScript.Shell
        foreach ($folder in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('DesktopDirectory'))) {
            if (-not $folder) { continue }
            $shortcut = $shell.CreateShortcut((Join-Path $folder 'SunnyTool Editor.lnk'))
            $shortcut.TargetPath = $bootstrapPython
            $shortcut.Arguments = '-E -B "' + $wrapper + '"'
            $shortcut.WorkingDirectory = $homePath
            $shortcut.WindowStyle = 7
            $shortcut.Save()
        }
        $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        $action = New-ScheduledTaskAction -Execute $bootstrapPython -Argument ('-E -B "{0}" --serve' -f $wrapper) -WorkingDirectory $homePath
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
        $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 2)
        try {
            Register-ScheduledTask -TaskName $startupTaskName -Description $startupDescription -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force -ErrorAction Stop | Out-Null
            $startupChanged = $true
            Start-ScheduledTask -TaskName $startupTaskName -ErrorAction Stop
        }
        catch {
            if ($_.CategoryInfo.Category -ne [Management.Automation.ErrorCategory]::PermissionDenied -and ($_.Exception.HResult -band 65535) -ne 5) { throw }
            $startupFallback = $true
            $run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
            New-Item -Path $run -Force | Out-Null
            New-ItemProperty -Path $run -Name 'SunnyToolLauncher' -Value ('"{0}" -E -B "{1}" --serve' -f $bootstrapPython, $wrapper) -PropertyType String -Force | Out-Null
            Write-Warning 'Task Scheduler permission was denied. User-logon startup is registered in HKCU instead; no administrative permission or system policy was changed. After a remote SSH installation, use the desktop shortcut in the signed-in Windows session or sign in again.'
        }
        if (-not $startupFallback) {
            $launcherReady = $false
            for ($attempt = 0; $attempt -lt 40; $attempt++) {
                Start-Sleep -Milliseconds 500
                try {
                    $report = Invoke-RestMethod -Uri 'http://127.0.0.1:8784/health' -TimeoutSec 1 -MaximumRedirection 0
                    if ($report.application -eq 'SunnyTool' -and $report.launcher -eq $true -and $report.runtime_schema -eq 1 -and $report.mode -eq 'editor-local' -and $report.version -eq $manifest.version) { $launcherReady = $true; break }
                }
                catch { }
            }
            if (-not $launcherReady) { throw 'Launcher did not start in the interactive Windows session. Sign in as the selected Windows user and retry; active.json will be restored.' }
        }
    }
    Push-Location -LiteralPath $destination
    try { Invoke-Python $venvPython @('-E', '-B', '-c', 'import sys; from pathlib import Path; from sunny_workstation.local_editor import ensure_launcher; ensure_launcher(Path(sys.argv[1]))', $homePath) }
    finally { Pop-Location }
    if (-not $SkipRegistration -and -not $startupFallback) {
        $run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
        $oldRun = Get-ItemProperty -LiteralPath $run -Name 'SunnyToolLauncher' -ErrorAction SilentlyContinue
        if ($oldRun -and $oldRun.SunnyToolLauncher.Contains($wrapper)) {
            Remove-ItemProperty -LiteralPath $run -Name 'SunnyToolLauncher'
        }
    }
    Write-JsonAtomic (Join-Path $homePath 'startup.json') @{ mode = $(if ($SkipRegistration) { 'manual' } elseif ($startupFallback) { 'user-run' } else { 'interactive-task' }); version = $manifest.version }
    Write-Output "Installed SunnyTool Editor $($manifest.version). Launcher is ready. Open SunnyTool Editor from the desktop or Start Menu to start http://127.0.0.1:8782/editor"
}
catch {
    if ($startupChanged) {
        try {
            $task = Get-ScheduledTask -TaskName $startupTaskName -ErrorAction SilentlyContinue
            if ($task -and $task.Description -eq $startupDescription) {
                if ($oldStartupTask) { Register-ScheduledTask -TaskName $startupTaskName -Xml $oldStartupTask -Force | Out-Null }
                else { Unregister-ScheduledTask -TaskName $startupTaskName -Confirm:$false }
            }
        }
        catch { Write-Warning 'Inspect the SunnyToolLauncher user task; unrelated tasks were preserved.' }
    }
    if ($activated) {
        if ($child) {
            try {
                if (-not $editorProcess) { $editorProcess = Get-OwnedEditorProcess $venvPython $destination $homePath $instance $child.Id }
                if ($editorProcess) {
                    $editorProcess.Refresh()
                    if (-not $editorProcess.HasExited) { $editorProcess.Kill(); $editorProcess.WaitForExit(10000) | Out-Null }
                    $editorProcess.Dispose()
                }
                else { Write-Warning 'No matching Editor ownership receipt exists; inspect the local health process without stopping unrelated services.' }
            }
            catch { Write-Warning 'The installer-owned health process already exited or needs local inspection.' }
        }
        if ($oldActive) { Write-JsonAtomic $activePath $oldActive }
        elseif (Test-Path -LiteralPath $activePath) { Remove-Item -LiteralPath $activePath }
        if ($dispatchArchived) { Write-JsonAtomic $dispatchPath $oldDispatch }
    }
    throw
}
finally {
    $zip.Dispose()
    if ($lockStream) { $lockStream.Dispose() }
}
