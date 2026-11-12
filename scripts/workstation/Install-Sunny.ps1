$ErrorActionPreference = 'Stop'
$homePath = Join-Path $env:LOCALAPPDATA 'SunnyGems\Workstation'
$config = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'connection.json') -Raw | ConvertFrom-Json
$archive = Join-Path $PSScriptRoot 'sunny-workstation.zip'
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $config.package_sha256) { throw 'Package checksum mismatch. Download the installer again.' }
$python = $null
foreach ($name in @('py.exe', 'python.exe')) {
    $command = Get-Command $name -ErrorAction SilentlyContinue
    if ($command) {
        $arguments = @('-c', 'import sys,tkinter; assert (3,11)<=sys.version_info[:2]<(3,15); print(sys.executable)')
        if ($name -eq 'py.exe') { $arguments = @('-3') + $arguments }
        $candidate = & $command.Source @arguments 2>$null
        if ($LASTEXITCODE -eq 0 -and $candidate) { $python = ($candidate | Select-Object -Last 1).Trim(); break }
    }
}
if (-not $python) {
    Write-Host 'Sunny Gems needs Python 3.12 with Tk. Installing the official Python package...'
    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) { throw 'Install Python 3.12 with Tcl/Tk from python.org, then run this installer again.' }
    & $winget.Source install --id Python.Python.3.12 --exact --source winget --scope user --accept-package-agreements --accept-source-agreements --disable-interactivity
    if ($LASTEXITCODE -ne 0) { throw 'Python setup did not finish. Existing files were preserved.' }
    $python = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
    if (-not (Test-Path -LiteralPath $python)) { throw 'Run the installer again after Python setup completes.' }
}
New-Item -ItemType Directory -Path $homePath -Force | Out-Null
$runtime = Join-Path $homePath 'runtime'
if (-not (Test-Path -LiteralPath (Join-Path $runtime 'Scripts\python.exe'))) {
    & $python -m venv $runtime
    if ($LASTEXITCODE -ne 0) { throw 'Virtual environment setup failed.' }
}
$python = Join-Path $runtime 'Scripts\python.exe'
$stage = Join-Path $homePath ('bootstrap-' + [guid]::NewGuid().ToString('N'))
Expand-Archive -LiteralPath $archive -DestinationPath $stage
Push-Location -LiteralPath $stage
try {
    & $python -B -m sunny_workstation.bootstrap --home $homePath --bundle $PSScriptRoot
    if ($LASTEXITCODE -ne 0) { throw 'Sunny Gems setup did not finish. Check the displayed error.' }
} finally { Pop-Location }
$resolvedStage = [IO.Path]::GetFullPath($stage)
if ($resolvedStage.StartsWith([IO.Path]::GetFullPath($homePath) + '\', [StringComparison]::OrdinalIgnoreCase) -and (Split-Path -Leaf $stage).StartsWith('bootstrap-')) { Remove-Item -LiteralPath $stage -Recurse -Force }
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Sunny Gems Máy trạm.lnk'))
$shortcut.TargetPath = Join-Path $runtime 'Scripts\pythonw.exe'
$shortcut.Arguments = '"' + (Join-Path $homePath 'desktop.py') + '" "' + $homePath + '"'
$shortcut.WorkingDirectory = $homePath
$shortcut.Save()
Start-Process -FilePath $shortcut.TargetPath -ArgumentList $shortcut.Arguments -WindowStyle Hidden
Write-Host 'Setup complete. Confirm pairing in the Sunny Gems window and Editor Studio.'
