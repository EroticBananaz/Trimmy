# Adds "Edit with Trimmy" to the right-click menu of video files in File Explorer
# (current user only, no admin needed). Safe to run again, e.g. if you move this folder.
# Run with -Remove to take it out again.
param([switch]$Remove)

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$extensions = '.mp4', '.mkv', '.mov', '.webm', '.avi'
$root = 'HKCU:\Software\Classes\SystemFileAssociations'

if ($Remove) {
    foreach ($ext in $extensions) {
        $key = "$root\$ext\shell\Trimmy"
        if (Test-Path $key) { Remove-Item $key -Recurse -Force }
    }
    Write-Host 'Removed "Edit with Trimmy" from the right-click menu.' -ForegroundColor Green
    exit 0
}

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

$command = '"' + $py + '" "' + (Join-Path $here 'Trimmy.pyw') + '" "%1"'
foreach ($ext in $extensions) {
    $key = "$root\$ext\shell\Trimmy"
    New-Item -Path "$key\command" -Force | Out-Null
    Set-ItemProperty -Path $key -Name '(default)' -Value 'Edit with Trimmy'
    Set-ItemProperty -Path $key -Name 'Icon' -Value (Join-Path $here 'assets\trimmy.ico')
    Set-ItemProperty -Path "$key\command" -Name '(default)' -Value $command
}
Write-Host ('Added "Edit with Trimmy" for ' + ($extensions -join ', ')) -ForegroundColor Green
