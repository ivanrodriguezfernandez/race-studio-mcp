# Runs once at first logon (from Autounattend.xml).
# 1. Installs the UTM guest tools (VirtIO network driver, SPICE agent) so the VM gets network.
# 2. Enables WinRM over HTTP with basic auth so Packer and Vagrant can connect.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Start-Transcript -Path C:\Windows\Temp\bootstrap.log -Append

# No automatic Windows Update. Set before the network driver exists: otherwise updates download
# right away and install on the next reboot (slow, and the box would depend on whatever
# Microsoft published that day), and later they would reboot the VM in the middle of a session.
$wu = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU'
New-Item -Path $wu -Force | Out-Null
New-ItemProperty -Path $wu -Name NoAutoUpdate -Value 1 -PropertyType DWord -Force | Out-Null

$tools = Get-PSDrive -PSProvider FileSystem |
    ForEach-Object { Get-ChildItem -Path $_.Root -Filter 'utm-guest-tools-*.exe' -ErrorAction SilentlyContinue } |
    Select-Object -First 1
if ($tools) {
    Write-Host "Installing $($tools.FullName)"
    Start-Process -FilePath $tools.FullName -ArgumentList '/S' -Wait
} else {
    Write-Warning 'UTM guest tools not found; network may not work'
}

Write-Host 'Waiting for a network adapter'
$deadline = (Get-Date).AddMinutes(5)
while (-not (Get-NetAdapter | Where-Object Status -eq 'Up') -and (Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 5
}
Get-NetConnectionProfile | Set-NetConnectionProfile -NetworkCategory Private

Write-Host 'Enabling WinRM'
Enable-PSRemoting -Force -SkipNetworkProfileCheck
winrm set winrm/config/service '@{AllowUnencrypted="true"}'
winrm set winrm/config/service/auth '@{Basic="true"}'
winrm set winrm/config/winrs '@{MaxMemoryPerShellMB="2048"}'
# Local admin accounts get a filtered token over the network unless this is set
New-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' `
    -Name LocalAccountTokenFilterPolicy -Value 1 -PropertyType DWord -Force | Out-Null
New-NetFirewallRule -DisplayName 'WinRM HTTP (Vagrant)' -Direction Inbound -Protocol TCP `
    -LocalPort 5985 -Action Allow -Profile Any | Out-Null

Set-LocalUser -Name vagrant -PasswordNeverExpires $true
Stop-Transcript
