# Installs a pinned Race Studio 3 release silently. Idempotent: skips if already installed.
param(
    [Parameter(Mandatory)] [string] $Url,
    [Parameter(Mandatory)] [string] $Sha256
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$uninstallKeys = @(
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
)
function Get-RaceStudio {
    Get-ItemProperty $uninstallKeys -ErrorAction SilentlyContinue |
        Where-Object { $_.DisplayName -like '*Race*Studio*3*' }
}

if ($rs3 = Get-RaceStudio) {
    Write-Host "Race Studio 3 already installed: $($rs3.DisplayName) $($rs3.DisplayVersion)"
    exit 0
}

$installer = Join-Path $env:TEMP (Split-Path $Url -Leaf)
Write-Host "Downloading $Url"
Invoke-WebRequest -Uri $Url -OutFile $installer -UseBasicParsing
$hash = (Get-FileHash $installer -Algorithm SHA256).Hash
if ($hash -ne $Sha256.ToUpper()) {
    throw "Checksum mismatch for $installer`: expected $Sha256, got $hash"
}

# Advanced Installer bootstrapper: /exenoui hides the EXE UI, /qn makes the MSI silent
Write-Host 'Installing Race Studio 3 (silent)'
$p = Start-Process -FilePath $installer -ArgumentList '/exenoui', '/qn', '/norestart' -PassThru
if (-not $p.WaitForExit(30 * 60 * 1000)) {
    throw 'Installer still running after 30 minutes (probably waiting on a dialog)'
}
if ($p.ExitCode -notin 0, 3010) {
    throw "Installer failed with exit code $($p.ExitCode)"
}
Remove-Item $installer

$rs3 = Get-RaceStudio
if (-not $rs3) { throw 'Installer finished but Race Studio 3 is not registered as installed' }
Write-Host "Installed: $($rs3.DisplayName) $($rs3.DisplayVersion)"
