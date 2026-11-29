#!/usr/bin/env python3
"""Screenshots and keyboard input over the VM's VNC console (see vnc-console.sh).

  vnc.py PORT shot OUT.png
  vnc.py PORT key NAME [NAME...]   (enter, tab, esc, up, down, win, f5, ctrl+a, alt+f4, ...)

Mouse events over VNC do not reach Windows in UTM VMs; use gui.sh for clicks. Typing text is
also better done with gui.sh: QEMU maps VNC keys with a US layout and the guest uses Spanish.
"""
import importlib.util
import socket
import struct
import sys
import time
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "vnc_screenshot", Path(__file__).resolve().parent.parent / "scripts" / "vnc-screenshot.py")
vnc_screenshot = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vnc_screenshot)

KEYS = {
    "enter": 0xff0d, "tab": 0xff09, "esc": 0xff1b, "backspace": 0xff08, "delete": 0xffff,
    "up": 0xff52, "down": 0xff54, "left": 0xff51, "right": 0xff53, "home": 0xff50, "end": 0xff57,
    "pageup": 0xff55, "pagedown": 0xff56, "space": 0x20,
    "ctrl": 0xffe3, "alt": 0xffe9, "shift": 0xffe1, "win": 0xffeb,
    **{f"f{i}": 0xffbd + i for i in range(1, 13)},
}


def keysym(name: str) -> int:
    if name in KEYS:
        return KEYS[name]
    if len(name) == 1:
        return ord(name)
    raise SystemExit(f"unknown key {name}")


def press(sock: socket.socket, combo: str) -> None:
    syms = [keysym(k) for k in combo.split("+")] if len(combo) > 1 else [keysym(combo)]
    for down in (True, False):
        for sym in syms if down else reversed(syms):
            sock.sendall(struct.pack(">BBxxI", 4, int(down), sym))
            time.sleep(0.03)


def main() -> None:
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    port, cmd, args = int(sys.argv[1]), sys.argv[2], sys.argv[3:]
    if cmd == "shot":
        w, h, pixels = vnc_screenshot.capture(port)
        vnc_screenshot.write_png(args[0], w, h, pixels)
        print(f"{args[0]}: {w}x{h}")
    elif cmd == "key":
        with socket.create_connection(("127.0.0.1", port), timeout=15) as sock:
            vnc_screenshot.handshake(sock)
            for combo in args:
                press(sock, combo)
                time.sleep(0.1)
            time.sleep(0.3)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
