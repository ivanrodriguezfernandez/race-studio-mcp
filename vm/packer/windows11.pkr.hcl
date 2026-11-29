# Builds a Vagrant box (UTM provider) with Windows 11 Pro ARM64, fully unattended.
# Run it through ../Makefile (`make box`): it builds the UTM plugin from source
# (../scripts/build-packer-plugin.sh) and passes the ISO variables.
packer {
  required_plugins {
    utm = {
      version = ">= 0.4.0"
      source  = "github.com/naveenrajm7/utm"
    }
  }
}

# ISO name and hash live in ../Makefile (single source of truth)
variable "iso_path" {
  type = string
}

variable "iso_sha256" {
  type        = string
  description = "Official SHA-256 published by Microsoft for the ISO"
}

variable "cpus" {
  type    = number
  default = 2
}

variable "memory" {
  type    = number
  default = 4096
}

variable "disk_size" {
  type        = number
  description = "MB"
  default     = 65536
}

variable "box_output" {
  type    = string
  default = "../boxes/windows11-arm64.box"
}

# UTM guest tools installer (VirtIO drivers for Windows ARM64), extracted by ../Makefile
variable "guest_tools_exe" {
  type = string
}

source "utm-iso" "windows11" {
  vm_name               = "rs3-windows11-build"
  vm_arch               = "aarch64"
  vm_backend            = "qemu"
  hypervisor            = true
  uefi_boot             = true
  cpus                  = var.cpus
  memory                = var.memory
  disk_size             = var.disk_size
  hard_drive_interface  = "nvme"
  display_hardware_type = "virtio-ramfb"

  iso_url      = var.iso_path
  iso_checksum = "sha256:${var.iso_sha256}"

  # Second disc with the answer file, the first-logon script and the guest tools installer
  # (Setup scans the root of every drive for Autounattend.xml)
  cd_files = [
    "${path.root}/answer/Autounattend.xml",
    "${path.root}/files/bootstrap.ps1",
    var.guest_tools_exe,
  ]
  # Do not attach the UTM guest tools ISO: it has its own Autounattend.xml at the root, which
  # Setup may pick instead of ours (it then stops at interactive keyboard/product key pages)
  guest_additions_mode = "disable"

  # Answer the "Press any key to boot from CD or DVD" prompt over VNC. It shows ~6-10 s after
  # power-on and Setup appears at ~20 s. Use the down arrow, not space: presses that land in
  # Setup must not activate anything (space clicked "Cancel" and the "Support" link).
  boot_wait    = "1s"
  boot_command = [join("", [for i in range(20) : "<down><wait1>"])]

  communicator   = "winrm"
  winrm_username = "vagrant"
  winrm_password = "vagrant"
  winrm_timeout  = "2h"

  shutdown_command = "shutdown /s /t 10 /f /d p:4:1 /c \"Packer Shutdown\""
  shutdown_timeout = "15m"

  # Run without manual confirmation steps
  display_nopause = true
  boot_nopause    = true
  export_nopause  = true
}

build {
  sources = ["source.utm-iso.windows11"]

  provisioner "powershell" {
    scripts = ["${path.root}/scripts/configure.ps1"]
  }

  # The first reboot after setup can take several minutes (pending servicing work), and WinRM
  # only comes back after its delayed start
  provisioner "windows-restart" {
    restart_timeout = "30m"
  }

  post-processor "utm-vagrant" {
    output               = var.box_output
    vagrantfile_template = "${path.root}/vagrantfile-windows.template"
    architecture         = "arm64"
    compression_level    = 6
  }
}
