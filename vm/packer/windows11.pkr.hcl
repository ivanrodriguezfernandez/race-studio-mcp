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

# Pinned UTM guest tools (https://getutm.app/downloads/utm-guest-tools-latest.iso redirects here)
variable "guest_tools_url" {
  type    = string
  default = "https://github.com/utmapp/qemu/releases/download/v10.0.2-utm/utm-guest-tools-0.1.271.iso"
}

variable "guest_tools_sha256" {
  type    = string
  default = "65b6a69b392ee01dd314c10f3dad9ebbf9c4160be43f5f0dd6bb715944d9095b"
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

  # Second disc with the answer file and first-logon script (Setup scans all drives)
  cd_files = [
    "${path.root}/answer/Autounattend.xml",
    "${path.root}/files/bootstrap.ps1",
  ]
  # UTM guest tools disc: VirtIO drivers for Windows ARM64, installed by bootstrap.ps1
  guest_additions_mode   = "attach"
  guest_additions_url    = var.guest_tools_url
  guest_additions_sha256 = var.guest_tools_sha256

  # Answer the "Press any key to boot from CD or DVD" prompt over VNC. It shows for ~5 s at a
  # point that depends on firmware timing, so keep pressing space for 40 s.
  boot_wait    = "1s"
  boot_command = [join("", [for i in range(40) : "<spacebar><wait1>"])]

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

  provisioner "windows-restart" {}

  post-processor "utm-vagrant" {
    output               = var.box_output
    vagrantfile_template = "${path.root}/vagrantfile-windows.template"
    architecture         = "arm64"
    compression_level    = 6
  }
}
