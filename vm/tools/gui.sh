#!/usr/bin/env bash
# Mouse and text input for the VM desktop through gui-server.ps1.
#
#   gui.sh start                                    upload and (re)start the server in the user's session
#   gui.sh "click 701 79" "type C:\x.zconf2" "keys {ENTER}"   run commands, wait until they are done
#
# Coordinates are screen pixels, the same as in vnc.py screenshots.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ "${1:-}" = start ]; then
  vagrant winrm -c 'New-Item -ItemType Directory -Force C:\Users\Public\gui | Out-Null' >/dev/null
  vagrant upload tools/gui-server.ps1 'C:/Users/Public/gui/server.ps1' >/dev/null
  vagrant winrm -e -c 'schtasks /End /TN GuiServer 2>$null | Out-Null; schtasks /Create /TN GuiServer /TR "powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File C:\Users\Public\gui\server.ps1" /SC ONCE /ST 23:59 /RU vagrant /IT /F | Out-Null; schtasks /Run /TN GuiServer | Out-Null' >/dev/null 2>&1
  echo "GUI server started"
  exit
fi

cmds=$(printf '%s\n' "$@")
vagrant winrm -c "Remove-Item C:\\Users\\Public\\gui\\done.txt -ErrorAction SilentlyContinue; Set-Content C:\\Users\\Public\\gui\\cmd.txt @'
$cmds
'@; \$t = 0; while (-not (Test-Path C:\\Users\\Public\\gui\\done.txt) -and \$t -lt 300) { Start-Sleep -Milliseconds 100; \$t++ }; if (Test-Path C:\\Users\\Public\\gui\\done.txt) { 'ok' } else { 'TIMEOUT: is the GUI server running? (gui.sh start)' }" 2>&1 | tail -1
