#!/usr/bin/env bash
# Puts the official Windows 11 ARM64 ISO in vm/iso/ and checks it against the SHA-256
# that Microsoft publishes on the download page.
#
# Microsoft rejects scripted downloads (anti-bot), so this opens the official page in the
# browser and picks the file up from ~/Downloads once it is complete.
#
# Usage: fetch-iso.sh <iso-file-name> <sha256>
set -euo pipefail

name=$1
sha256=$2
cd "$(dirname "$0")/.."
dest="iso/$name"
src="$HOME/Downloads/$name"

verify() { [ "$(shasum -a 256 "$1" | cut -d' ' -f1)" = "$sha256" ]; }

if [ -f "$dest" ]; then
  verify "$dest" && { echo "ISO already in place and verified: $dest"; exit 0; }
  echo "Checksum mismatch for $dest" >&2
  exit 1
fi

if [ ! -f "$src" ]; then
  echo "Opening Microsoft's download page. Choose:"
  echo "  Windows 11 (multi-edition ISO for Arm64) > Download Now > English > Confirm > Arm64 Download"
  open "https://www.microsoft.com/en-us/software-download/windows11arm64"
  echo "Waiting for $src ..."
  # Safari writes <name>.download and Chrome <name>.crdownload until the download completes
  until [ -f "$src" ] && [ ! -e "$src.download" ] && [ ! -e "$src.crdownload" ]; do
    sleep 10
  done
fi

echo "Verifying SHA-256 (takes a minute)..."
if ! verify "$src"; then
  echo "Checksum mismatch: $src is not the expected ISO (Microsoft may have published a new build;" \
       "update ISO_NAME and ISO_SHA256 in vm/Makefile from the download page)" >&2
  exit 1
fi
mkdir -p iso
mv "$src" "$dest"
echo "ISO verified and moved to $dest"
