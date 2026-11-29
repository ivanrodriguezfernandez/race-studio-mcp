# VM UI tools

Helpers to drive Race Studio 3 inside the VM from the Mac, e.g. to check that a configuration
generated or read by the MCP looks the same in Race Studio 3. This is how the MCP output was
verified against Race Studio 3.85.18 (see `docs/zconf2-format.md`).

| Tool | What it does |
|---|---|
| `vnc-console.sh enable [port]` | Adds a VNC console on `127.0.0.1:5920` to the VM (restarts it); `disable` removes it |
| `vnc.py PORT shot out.png` | Screenshot of the VM screen |
| `vnc.py PORT key esc ctrl+a ...` | Key presses |
| `gui.sh start` | Starts `gui-server.ps1` in the Windows desktop session |
| `gui.sh "click X Y" "double X Y" "type TEXT" "keys {ENTER}"` | Mouse clicks and text, through that server |

Mouse events sent over VNC do not reach Windows in UTM VMs, and QEMU maps VNC keys with a US layout
while the guest uses a Spanish keyboard, so clicks and text go through `gui-server.ps1` (Windows APIs
and `SendKeys`), started via WinRM as a task in the logged-on user's session.

Example: import a configuration in Race Studio 3 (coordinates from a screenshot):

```bash
tools/vnc-console.sh enable
tools/gui.sh start
tools/gui.sh "double 36 228"            # Race Studio 3 desktop icon
tools/vnc.py 5920 shot /tmp/s.png       # look, find the next coordinates
tools/gui.sh "click 67 41"              # configurations
tools/gui.sh "click 701 79"             # Import
tools/gui.sh "type C:\Users\vagrant\Documents\RS3 samples\my.zconf2" "keys {ENTER}"
```
