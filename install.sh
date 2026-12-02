#!/usr/bin/env bash
# Per-user installer for Boymoder AI Plugin (no root required).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_HOME="$HOME/.local/bin"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
INSTALL_DIR="$DATA_HOME/boymoder-pet"

DO_LAUNCH=1
DO_AUTOSTART=0
DO_CONNECT=0

while [ $# -gt 0 ]; do
  case "$1" in
    --no-launch) DO_LAUNCH=0 ;;
    --autostart) DO_AUTOSTART=1 ;;
    --connect) DO_CONNECT=1 ;;
    -h|--help)
      cat <<'EOF'
Usage: ./install.sh [options]
  --autostart   Enable desktop login autostart (~/.config/autostart)
  --connect     Install hooks for detected AI agents (Claude, Codex, OpenCode, Cursor)
  --no-launch   Install without starting Boymoder Pet immediately
EOF
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
  shift
done

echo "[boymoder-pet] Checking Python 3.10+ and GTK4 dependencies..."
PYTHON_BIN="$(command -v /usr/bin/python3 || command -v python3 || true)"
if [ -z "$PYTHON_BIN" ]; then
  echo "[boymoder-pet] python3 is required." >&2
  exit 1
fi

if ! "$PYTHON_BIN" -c 'import sys; assert sys.version_info >= (3, 10); import gi; gi.require_version("Gtk", "4.0"); from gi.repository import Gtk; import cairo' 2>/dev/null; then
  echo "[boymoder-pet] Missing GTK 4 / PyGObject / pycairo for $PYTHON_BIN." >&2
  echo "  Arch Linux:    sudo pacman -S python-gobject python-cairo gtk4 gtk4-layer-shell" >&2
  echo "  Ubuntu/Debian: sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 libgtk4-layer-shell0" >&2
  echo "  Fedora:        sudo dnf install python3-gobject python3-cairo gtk4 gtk4-layer-shell" >&2
  exit 1
fi

echo "[boymoder-pet] Installing to $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR" "$BIN_HOME" "$DATA_HOME/applications"
rm -rf "$INSTALL_DIR/boymoder_pet" "$INSTALL_DIR/packs" "$INSTALL_DIR/bin" "$INSTALL_DIR/data"
cp -r "$SCRIPT_DIR/boymoder_pet" "$INSTALL_DIR/boymoder_pet"
cp -r "$SCRIPT_DIR/packs" "$INSTALL_DIR/packs"
cp -r "$SCRIPT_DIR/bin" "$INSTALL_DIR/bin"
cp -r "$SCRIPT_DIR/data" "$INSTALL_DIR/data"
cp "$SCRIPT_DIR/LICENSE" "$SCRIPT_DIR/THIRD-PARTY-NOTICES.txt" "$INSTALL_DIR/"
chmod +x "$INSTALL_DIR/bin/boymoder-pet"

ln -sf "$INSTALL_DIR/bin/boymoder-pet" "$BIN_HOME/boymoder-pet"

# Install desktop entry & icons
sed "s|^Exec=.*|Exec=$BIN_HOME/boymoder-pet run|" "$SCRIPT_DIR/data/dev.akuur.BoymoderPet.desktop" \
  > "$DATA_HOME/applications/dev.akuur.BoymoderPet.desktop"
cat > "$DATA_HOME/applications/dev.akuur.BoymoderPet.Settings.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Boymoder Pet Options
Exec=$BIN_HOME/boymoder-pet settings
Icon=boymoder-pet
NoDisplay=true
StartupWMClass=dev.akuur.BoymoderPet.Settings
EOF

for sz in 48 64 128 256 512; do
  ICON_DIR="$DATA_HOME/icons/hicolor/${sz}x${sz}/apps"
  mkdir -p "$ICON_DIR"
  cp "$SCRIPT_DIR/data/icons/boymoder-pet-${sz}.png" "$ICON_DIR/boymoder-pet.png"
done

command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$DATA_HOME/icons/hicolor" >/dev/null 2>&1 || true
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DATA_HOME/applications" >/dev/null 2>&1 || true

if [ "$DO_AUTOSTART" -eq 1 ]; then
  mkdir -p "$CONFIG_HOME/autostart"
  cp "$DATA_HOME/applications/dev.akuur.BoymoderPet.desktop" "$CONFIG_HOME/autostart/dev.akuur.BoymoderPet.desktop"
  echo "[boymoder-pet] Enabled autostart in $CONFIG_HOME/autostart/"
fi

if [ "$DO_CONNECT" -eq 1 ]; then
  "$BIN_HOME/boymoder-pet" connect all || true
fi

if [ "$DO_LAUNCH" -eq 1 ] && { [ -n "${WAYLAND_DISPLAY:-}" ] || [ -n "${DISPLAY:-}" ]; }; then
  "$BIN_HOME/boymoder-pet" stop >/dev/null 2>&1 || true
  nohup "$BIN_HOME/boymoder-pet" run >/dev/null 2>&1 &
  echo "[boymoder-pet] Launched Boymoder Pet!"
else
  echo "[boymoder-pet] Installed. Start anytime with: $BIN_HOME/boymoder-pet run"
fi
