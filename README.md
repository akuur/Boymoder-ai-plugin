<div align="center">

<img src="data/icons/boymoder-pet-128.png" width="108" height="108" alt="Boymoder Pet Logo" />

# Boymoder AI Plugin (`boymoder-pet`)

**A clean-room, MIT-licensed Linux desktop pet & AI coding agent companion built with GTK 4, pycairo, and gtk4-layer-shell.**

![License: MIT](https://img.shields.io/badge/License-MIT-ff6b8b.svg)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-8b7cff.svg)
![GTK 4 · Wayland](https://img.shields.io/badge/GTK%204-Wayland%20Layer%20Shell-38bdf8.svg)
![Release v0.2.0](https://img.shields.io/badge/Release-v0.2.0-4ade80.svg)

<br/>

![Boymoder and the Glegle Crew](docs/screenshots/cast-showcase.png)

</div>

---

## Highlights

- **Native Wayland Click-Through Overlay (`gtk4-layer-shell`)**: Floats cleanly above windows across multiple monitors (with automatic X11 fallback), limiting pointer input strictly to the pet sprites so the rest of your screen clicks straight through.
- **Reacts Live to Your AI Coding Agents**:
  - **Google Antigravity** *(built-in read-only watcher)*: Reads `~/.gemini/antigravity/conversation_summaries.db` to mirror running tasks, waiting approvals, completions, and spawned subagents.
  - **OpenCode**: Built-in process watcher plus optional lightweight plugin (`boymoder-pet connect opencode`).
  - **Codex CLI**: Process & SQLite watcher plus optional `notify` hook (`boymoder-pet connect codex`).
  - **Claude Code & Cursor**: Idempotent hook installer with automatic `.boymoder-pet.bak` backups (`boymoder-pet connect claude` / `cursor`).
  - **Auto-Start With AI Agents**: Toggle once in Options (or run `boymoder-pet watch-agents`) so Boymoder wakes up automatically via `systemd --user` or XDG autostart whenever an agent launches.
- **Expressive Shimeji Physics & Interactions**:
  - Walk, run, wall-climb, ceiling-crawl, jump, fall, bounce off screen edges, and grab-and-throw with pendulum tilt and squash/stretch landings.
  - Headpat with a gentle click/tap (requires exceeding the drag deadzone to pick up and throw).
  - Signature Boymoder activities: sitting with knees up coding on her laptop while sipping coffee, scrolling her phone, gaming, listening to music, reading, chatting, dancing, stretching, and taking cozy naps.
- **Meet the Cast + Party Mode**:
  - **Boymoder** — Main companion with `64` poses and **2,000** unique expression-matched quips (`100` per action).
  - **Astolfo** — Optional main companion with `54` custom poses and **2,000** custom quips selectable in Options or the quick menu.
  - **4 Underpaid Caffeinated Glegles** — **Matcha Boba**, **Coffee**, **Frog Mug**, and **Energy Drink**, each with dedicated climbing/ceiling animations and **800+** quips (`<= 32` chars).
  - Enable **Party Mode** to keep Glegles wandering around your screen, or let them auto-spawn whenever an agent starts nested subagents.
- **Frosted-Glass Options Window & Quick Menu**:
  - Sidebar UI with animated sprite previews, live frosted translucency slider (`45%`–`100%`), `0%`–`100%` sound volume slider (`50%` default), smooth 60 FPS mouse-wheel scrolling, live-updating stats, and a non-intrusive automatic update checker.

---

## Screenshots

<p align="center">
  <img src="docs/screenshots/options-characters.png" width="840" alt="Options — Characters & Party Mode" />
</p>

<details>
<summary>More Options Pages (Agents, Behavior & Live Stats)</summary>

| Coding Agents | Behavior & Watchers | Live Stats |
| :---: | :---: | :---: |
| <img src="docs/screenshots/options-agents.png" width="280" alt="Agents Page" /> | <img src="docs/screenshots/options-behavior.png" width="280" alt="Behavior Page" /> | <img src="docs/screenshots/options-stats.png" width="280" alt="Stats Page" /> |

</details>

---

## Requirements (Linux)

- **Python 3.10+**
- **GTK 4**, **PyGObject**, **pycairo**, and **gtk4-layer-shell**:
  - **Arch Linux**:
    ```bash
    sudo pacman -S python-gobject python-cairo gtk4 gtk4-layer-shell
    ```
  - **Ubuntu / Debian**:
    ```bash
    sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 libgtk4-layer-shell0
    ```
  - **Fedora**:
    ```bash
    sudo dnf install python3-gobject python3-cairo gtk4 gtk4-layer-shell
    ```

---

## Installation & Quickstart

Clone and install per-user to `~/.local/bin/boymoder-pet` (no root required):

```bash
git clone https://github.com/akuur/Boymoder-ai-plugin.git
cd Boymoder-ai-plugin
./install.sh
```

Or run directly from the repository without installing:

```bash
./bin/boymoder-pet run
```

Installer flags:
- `./install.sh --connect` — Install agent hooks for detected AI CLIs/IDEs
- `./install.sh --autostart` — Enable desktop login autostart
- `./install.sh --no-launch` — Install files without starting immediately

To uninstall later:

```bash
./uninstall.sh
```

---

## CLI Reference

| Command | Description |
| :--- | :--- |
| `boymoder-pet run` | Launch the multi-monitor desktop pet overlay |
| `boymoder-pet run --smoke-test` | Verify GTK4, layer-shell, monitors, and packs, then exit |
| `boymoder-pet settings` | Open the frosted-glass Options window |
| `boymoder-pet status` | Print running status, active agent state, and connections |
| `boymoder-pet connect <provider\|all>` | Install hooks (`opencode`, `codex`, `claude`, `cursor`, `all`) |
| `boymoder-pet disconnect <provider\|all>` | Cleanly remove managed hooks and restore backups |
| `boymoder-pet watch-agents` | Lightweight stdlib daemon loop for Auto-Start With AI Agents |
| `boymoder-pet demo` | Cycle through all pet reaction states |
| `boymoder-pet stop` | Stop the running Boymoder Pet daemon |

---

## Custom Character Packs

Drop a folder into `~/.local/share/boymoder-pet/packs/<id>/` containing a `poses/` directory of PNGs plus optional `pack.json` and `quips.json` manifests, then click **Reload** in the **Characters** tab.

---

## Development & Tests

```bash
python3 -m compileall -q boymoder_pet tests
python3 -m unittest discover -s tests -v
```

## License

MIT License — see [LICENSE](LICENSE) and [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt).
