#!/usr/bin/env bash
# Per-user uninstaller for Boymoder AI Plugin.
set -euo pipefail

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_HOME="$HOME/.local/bin"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
INSTALL_DIR="$DATA_HOME/boymoder-pet"

if [ -x "$BIN_HOME/boymoder-pet" ]; then
  "$BIN_HOME/boymoder-pet" stop >/dev/null 2>&1 || true
  "$BIN_HOME/boymoder-pet" disconnect all >/dev/null 2>&1 || true
fi

rm -f "$BIN_HOME/boymoder-pet"
rm -f "$DATA_HOME/applications/dev.akuur.BoymoderPet.desktop"
rm -f "$CONFIG_HOME/autostart/dev.akuur.BoymoderPet.desktop"
for sz in 64 128 256; do
  rm -f "$DATA_HOME/icons/hicolor/${sz}x${sz}/apps/boymoder-pet.png"
done
rm -rf "$INSTALL_DIR"

echo "[boymoder-pet] Uninstalled. User settings in $CONFIG_HOME/boymoder-pet were kept."
