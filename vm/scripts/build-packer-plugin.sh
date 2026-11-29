#!/usr/bin/env bash
# Builds the Packer UTM plugin from a pinned commit and installs it into $PACKER_PLUGIN_PATH.
#
# The latest release (v4.0.0) predates UTM 5 and refuses to run with it; UTM 5 support
# (driver_5_0.go) is only on the main branch so far. Drop this script and go back to
# `packer init` once a release includes it.
#
# Usage: build-packer-plugin.sh <commit>
set -euo pipefail

commit=$1
cd "$(dirname "$0")/.."
src=cache/packer-plugin-utm

if [ ! -d "$src/.git" ]; then
  git clone -q https://github.com/naveenrajm7/packer-plugin-utm.git "$src"
fi
git -C "$src" fetch -q origin
git -C "$src" -c advice.detachedHead=false checkout -q "$commit"

# Mark the build as a dev version so it is never mistaken for an official release
(cd "$src" && go build -o packer-plugin-utm \
  -ldflags "-X github.com/naveenrajm7/packer-plugin-utm/version.VersionPrerelease=dev" .)

packer plugins install --path "$src/packer-plugin-utm" github.com/naveenrajm7/utm
