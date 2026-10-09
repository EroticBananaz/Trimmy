# Creates a "Trimmy" shortcut (with the green scissors icon) on your Desktop
# and in the Start menu. Safe to run again, e.g. if you move this folder.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

# Find pythonw.exe (runs Python without a console window)
$py = $null
$cmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if ($cmd) { $py = $cmd.Source }
if (-not $py) {
    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($cmd) { $py = Join-Path (Split-Path $cmd.Source) "pythonw.exe" }
}
if (-not $py -or -not (Test-Path $py)) {
    Write-Host "Couldn't find pythonw.exe. Make sure Python is installed and on your PATH." -ForegroundColor Red
    exit 1
}

$shell = New-Object -ComObject WScript.Shell
function New-TrimmyShortcut($path) {
    $s = $shell.CreateShortcut($path)
    $s.TargetPath = $py
    $s.Arguments = '"' + (Join-Path $here 'Trimmy.pyw') + '"'
    $s.WorkingDirectory = $here
    $s.IconLocation = (Join-Path $here 'assets\trimmy.ico') + ',0'
    $s.Description = 'Trimmy - quick video trimmer'
    $s.Save()
    Write-Host "Created $path" -ForegroundColor Green
}

New-TrimmyShortcut (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Trimmy.lnk')
New-TrimmyShortcut (Join-Path ([Environment]::GetFolderPath('Programs')) 'Trimmy.lnk')
