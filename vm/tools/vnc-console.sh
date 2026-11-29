#!/usr/bin/env bash
# Enables or disables a VNC console on localhost for the Vagrant VM, to script UI checks
# (vnc.py) without touching the UTM window. Restarts the VM.
#
# Usage: vnc-console.sh enable [port]   (default port 5920, only reachable from this Mac)
#        vnc-console.sh disable
set -euo pipefail

mode=${1:?enable or disable}
port=${2:-5920}
cd "$(dirname "$0")/.."

uuid=$(utmctl list | awk '/ Race Studio 3$/ {print $1}')
[ -n "$uuid" ] || { echo "VM 'Race Studio 3' not found in UTM (run vagrant up first)" >&2; exit 1; }

vagrant halt
osascript - "$uuid" "$mode" "$((port - 5900))" <<'EOF'
on run argv
  -- (names like "mode" or "display" would clash with UTM's scripting terms)
  set {vmId, vncAction, vncDisplay} to argv
  tell application "UTM"
    set vm to virtual machine id vmId
    set config to configuration of vm
    set newArgs to {}
    repeat with a in (qemu additional arguments of config)
      if argument string of a does not start with "-vnc" then set end of newArgs to (contents of a)
    end repeat
    if vncAction is "enable" then set end of newArgs to {argument string:"-vnc 127.0.0.1:" & vncDisplay}
    set qemu additional arguments of config to newArgs
    update configuration of vm with config
  end tell
end run
EOF
# vagrant_utm sometimes loses an AppleScript call right after booting (-609): retry once
vagrant up --no-provision || vagrant up --no-provision
[ "$mode" = enable ] && echo "VNC console on 127.0.0.1:$port"
