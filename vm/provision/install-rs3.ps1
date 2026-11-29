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

# The installer looks for the VC++ 2015-2022 x64 runtime at
# HKLM\SOFTWARE\Microsoft\DevDiv\VC\Servicing\14.0\RuntimeMinimum. On Windows on ARM that
# runtime (ARM64X binaries, which also serve x64 apps) registers as ...\14.0\Runtime_arm64
# instead, so the installer never finds it, runs its bundled copy, still does not find it
# and aborts with error 1603. Install the bundled runtime ourselves and register it where
# the installer looks.
if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
    $setup = Join-Path $env:TEMP 'rs3-setup'
    # /extract silently does nothing unless the target directory already exists
    New-Item -ItemType Directory -Path $setup -Force | Out-Null
    Start-Process -FilePath $installer -ArgumentList "/extract:`"$setup`"" -Wait
    $vcredist = Get-ChildItem $setup -Recurse -Filter 'VC_redist.x64.exe' | Select-Object -First 1
    if (-not $vcredist) { throw "VC_redist.x64.exe not found in the extracted installer ($setup)" }
    Write-Host "Installing $($vcredist.VersionInfo.FileVersion) VC++ runtime bundled with Race Studio 3"
    Start-Process -FilePath $vcredist.FullName -ArgumentList '/install', '/quiet', '/norestart' -Wait
    Remove-Item $setup -Recurse -Force

    $servicing = 'HKLM:\SOFTWARE\Microsoft\DevDiv\VC\Servicing\14.0'
    $runtime = Get-ItemProperty "$servicing\Runtime_arm64" -ErrorAction SilentlyContinue
    if (-not $runtime.Version) { throw "No VC++ 14.0 runtime registered under $servicing\Runtime_arm64" }
    New-Item -Path "$servicing\RuntimeMinimum" -Force | Out-Null
    New-ItemProperty -Path "$servicing\RuntimeMinimum" -Name Version -Value $runtime.Version -PropertyType String -Force | Out-Null
    New-ItemProperty -Path "$servicing\RuntimeMinimum" -Name Install -Value 1 -PropertyType DWord -Force | Out-Null
    Write-Host "Registered VC++ runtime $($runtime.Version) for the installer's x64 check"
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
# Best effort: Windows Installer can keep the bootstrapper open for a while after setup ends
Remove-Item $installer -ErrorAction SilentlyContinue

$rs3 = Get-RaceStudio
if (-not $rs3) { throw 'Installer finished but Race Studio 3 is not registered as installed' }
Write-Host "Installed: $($rs3.DisplayName) $($rs3.DisplayVersion)"
