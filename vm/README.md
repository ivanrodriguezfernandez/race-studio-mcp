# Race Studio 3 VM

A reproducible Windows 11 ARM64 virtual machine with AiM Race Studio 3, for Apple Silicon Macs.

This is the development and validation environment: it lets the MCP server be checked against Race Studio 3,
and its Windows install tested, without a Windows PC. End users run the server on their own Windows PC with
Race Studio 3 (see the [main README](../README.md)).

- **Packer** builds a Vagrant box from the official Windows ISO, fully unattended
  ([packer-plugin-utm](https://github.com/naveenrajm7/packer-plugin-utm)).
- **Vagrant** creates the VM on [UTM](https://mac.getutm.app/) and installs a pinned Race Studio 3 release
  ([vagrant_utm](https://github.com/naveenrajm7/vagrant_utm)).

Race Studio 3 is an x64 app; Windows 11 ARM runs it through its built-in emulation. Expect configuration
work (create, edit, import/export `.zconf2`) to work. Talking to a real dash over USB/WiFi from an ARM VM
is not expected to work (AiM drivers are x64 only).

## Requirements

```bash
brew install --cask utm vagrant
vagrant plugin install vagrant_utm
# Packer: https://developer.hashicorp.com/packer/install (or brew install hashicorp/tap/packer)
# Go (to build the Packer UTM plugin from source): https://go.dev/dl/
```

## Usage

```bash
make up         # ISO -> base box -> VM with Race Studio 3
```

Step by step:

| Command | What it does |
|---|---|
| `make iso` | Opens Microsoft's download page, waits for the ISO in `~/Downloads`, verifies Microsoft's published SHA-256 and moves it to `iso/` |
| `make plugin` | Builds the Packer UTM plugin from a pinned commit (the latest release does not support UTM 5) |
| `make box` | Builds `boxes/windows11-arm64.box` (about 20 min on an M2 Pro, unattended; 11 GB) |
| `vagrant up` | Creates the VM, installs Race Studio 3 and copies `../samples` to `Documents\RS3 samples` (about 10 min) |
| `make destroy` / `make clean` | Delete the VM / also the box and build artifacts |

Nothing large is committed: the ISO, the box, downloaded installers and the plugin build are in `.gitignore`.

On the first build macOS asks to let the terminal control UTM: allow it. A UTM window shows the
installation; leave it alone (Packer types the "press any key to boot" keystroke over VNC).

<img src="../docs/images/windows-unattended-install.png" alt="Windows 11 installing unattended during make box" width="480">

`make up` runs `vagrant up` a second time if the first one stops with `UTM got an error: Connection is
invalid. (-609)` right after "Booting VM": UTM sometimes drops an AppleScript call while starting the VM.

To see what a build is doing, `scripts/vnc-screenshot.py <port> out.png` saves the VM console (the VNC
port is in the Packer log: "Found available VNC port"). Add `PACKER_FLAGS=-on-error=abort` to `make box`
to keep a failed build VM for inspection.

## Using the VM

- Open the VM window from UTM, or connect over RDP to `localhost:53389` (user `vagrant`, password `vagrant`).
- Copy more files in: `vagrant upload <file> "C:/Users/vagrant/Documents/RS3 samples/"`.
- Run commands: `vagrant winrm -c "Get-ChildItem 'C:/Users/vagrant/Documents/RS3 samples'"`.
- Drive Race Studio 3 from the Mac (screenshots, clicks, text): [tools/](tools/README.md).
- To test the MCP server here, use an x64 Python: this VM is Windows on ARM and one dependency
  (`cryptography`) has no ARM64 build, while end users run regular x64 Windows. For example
  `uv tool install --python cpython-3.13-windows-x86_64-none <release zip>`, or set
  `UV_PYTHON=cpython-3.13-windows-x86_64-none` before running the `.mcpb`'s `uv run` command.

Configurations from `../samples` can be imported from Race Studio 3's configuration page (Import):

![A configuration imported in Race Studio 3](../docs/images/rs3-configurations.png)

## Pinned versions

| What | Where |
|---|---|
| Windows ISO name and SHA-256 | `Makefile` (`ISO_NAME`, `ISO_SHA256`) |
| UTM guest tools (VirtIO drivers) and SHA-256 | `Makefile` (`GUEST_TOOLS_*`) |
| Packer UTM plugin commit | `Makefile` (`PLUGIN_COMMIT`) |
| Race Studio 3 installer URL and SHA-256 | `Vagrantfile` |

When Microsoft publishes a new ISO build, update `ISO_NAME`/`ISO_SHA256` from the download page (it lists
the SHA-256 of every language). New Race Studio 3 releases are listed at
<https://www.aim-sportline.com/docs/racestudio3/html/release/download-release.html>.

The VM uses the well-known `vagrant`/`vagrant` credentials and WinRM over HTTP. It is only reachable
from the Mac (UTM port forwarding to localhost), but do not expose those ports.

## Windows on ARM notes

Things that differ from a regular x64 Windows install, and how this setup handles them:

- **Answer file.** The UTM guest tools ISO carries its own `Autounattend.xml`; if attached during setup,
  Windows may use it instead of ours. Only the guest tools installer is put on our answer disc.
- **Race Studio 3 setup fails with 1603.** Its installer checks for the VC++ 2015-2022 x64 runtime under
  `HKLM\SOFTWARE\Microsoft\DevDiv\VC\Servicing\14.0\RuntimeMinimum`, but on ARM64 the runtime registers as
  `14.0\Runtime_arm64`. `provision/install-rs3.ps1` installs the runtime bundled with Race Studio 3 and
  registers it under the key the installer looks for.
- **Windows Update** is disabled (`NoAutoUpdate` policy) so the box does not depend on whatever Microsoft
  published on build day and the VM does not reboot in the middle of a session. Update manually if needed.
- **Language.** English UI, Spanish keyboard (`Autounattend.xml`).
