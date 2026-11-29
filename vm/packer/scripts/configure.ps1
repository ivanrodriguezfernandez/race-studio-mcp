# Base tweaks for a long-lived desktop VM. Runs from Packer over WinRM.
$ErrorActionPreference = 'Stop'

# Never sleep, no hibernation file
powercfg /hibernate off
powercfg /change standby-timeout-ac 0
powercfg /change monitor-timeout-ac 0

# Remote Desktop (Vagrant forwards it to localhost:53389)
Set-ItemProperty -Path 'HKLM:\System\CurrentControlSet\Control\Terminal Server' -Name fDenyTSConnections -Value 0
Enable-NetFirewallRule -DisplayGroup 'Remote Desktop'

# Show file extensions (.zconf2, .xrk...) in Explorer
$adv = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'
New-ItemProperty -Path $adv -Name HideFileExt -Value 0 -PropertyType DWord -Force | Out-Null
