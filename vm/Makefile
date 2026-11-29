# Reproducible Race Studio 3 VM: Windows 11 ARM64 on UTM, built with Packer, run with Vagrant.
#
#   make up        # everything: ISO -> base box -> VM with Race Studio 3
#   make box       # only build the base box (~1 h, unattended)
#   make destroy   # delete the VM (the box is kept)

# Official ISO and the SHA-256 Microsoft publishes for it
# (https://www.microsoft.com/en-us/software-download/windows11arm64)
ISO_NAME   := Windows11_Client_arm64_en-us_26300_9457.iso
ISO_SHA256 := 8992f2d2cfd2fa647e579e9eb31fc21f34da8333c29b6170fde17d2ed6623e9c

# Packer UTM plugin built from source: the latest release does not support UTM 5
PLUGIN_COMMIT := fccda3be64189b5c057f6076184be7906475a1f2
export PACKER_PLUGIN_PATH := $(CURDIR)/.packer-plugins
PLUGIN        := $(PACKER_PLUGIN_PATH)/.installed-$(PLUGIN_COMMIT)

# Keep Packer's download cache (guest tools ISO) inside the project
export PACKER_CACHE_DIR := $(CURDIR)/cache/packer

# Extra flags for packer build, e.g. PACKER_FLAGS=-on-error=abort keeps a failed VM for inspection
PACKER_FLAGS ?=

ISO     := iso/$(ISO_NAME)
BOX     := boxes/windows11-arm64.box
BOX_SRC := $(wildcard packer/*.pkr.hcl packer/*.template packer/answer/* packer/files/* packer/scripts/*)

.PHONY: up iso plugin box provision destroy clean

up: $(BOX)
	vagrant up

iso: $(ISO)

$(ISO):
	scripts/fetch-iso.sh "$(ISO_NAME)" "$(ISO_SHA256)"

plugin: $(PLUGIN)

$(PLUGIN):
	scripts/build-packer-plugin.sh "$(PLUGIN_COMMIT)"
	touch "$@"

box: $(BOX)

$(BOX): $(ISO) $(PLUGIN) $(BOX_SRC)
	cd packer && packer build -force $(PACKER_FLAGS) \
		-var iso_path="../$(ISO)" -var iso_sha256="$(ISO_SHA256)" -var box_output="../$(BOX)" .
	# a rebuilt box must replace the one Vagrant already imported
	vagrant box remove rs3/windows11-arm64 --all --force 2>/dev/null || true

provision:
	vagrant provision

destroy:
	vagrant destroy -f

clean: destroy
	vagrant box remove rs3/windows11-arm64 --all --force 2>/dev/null || true
	rm -rf boxes packer/output-* .packer-plugins
