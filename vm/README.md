# Race Studio 3 VM

A reproducible Windows 11 ARM64 virtual machine with AiM Race Studio 3, for Apple Silicon Macs.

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
| `make box` | Builds `boxes/windows11-arm64.box` (about an hour, unattended) |
| `vagrant up` | Creates the VM, installs Race Studio 3 and copies `../samples` to `Documents\RS3 samples` |
| `make destroy` / `make clean` | Delete the VM / also the box and build artifacts |

Nothing large is committed: the ISO, the box, downloaded installers and the plugin build are in `.gitignore`.

On the first build macOS asks to let the terminal control UTM: allow it. A UTM window shows the
installation; leave it alone (Packer types the "press any key to boot" keystroke over VNC).

## Using the VM

- Open the VM window from UTM, or connect over RDP to `localhost:53389` (user `vagrant`, password `vagrant`).
- Copy more files in: `vagrant upload <file> "C:/Users/vagrant/Documents/RS3 samples/"`.
- Run commands: `vagrant winrm -c "Get-ChildItem 'C:/Users/vagrant/Documents/RS3 samples'"`.

## Pinned versions

| What | Where |
|---|---|
| Windows ISO name and SHA-256 | `Makefile` (`ISO_NAME`, `ISO_SHA256`) |
| Packer UTM plugin commit | `Makefile` (`PLUGIN_COMMIT`) |
| Race Studio 3 installer URL and SHA-256 | `Vagrantfile` |

When Microsoft publishes a new ISO build, update `ISO_NAME`/`ISO_SHA256` from the download page (it lists
the SHA-256 of every language). New Race Studio 3 releases are listed at
<https://www.aim-sportline.com/docs/racestudio3/html/release/download-release.html>.

The VM uses the well-known `vagrant`/`vagrant` credentials and WinRM over HTTP. It is only reachable
from the Mac (UTM port forwarding to localhost), but do not expose those ports.
