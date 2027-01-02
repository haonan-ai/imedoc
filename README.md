# imedoc

[![PyPI](https://img.shields.io/pypi/v/imedoc.svg)](https://pypi.org/project/imedoc/)
[![CI](https://github.com/haonan-ai/imedoc/actions/workflows/ci.yml/badge.svg)](https://github.com/haonan-ai/imedoc/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/haonan-ai/imedoc)](https://github.com/haonan-ai/imedoc/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/haonan-ai/imedoc/blob/main/LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776ab.svg)](https://pypi.org/project/imedoc/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](https://pypi.org/project/imedoc/)

**Zero-dependency Linux (Ubuntu/Debian `apt`, CachyOS/Arch `pacman`, Fedora/RPM `dnf`, and openSUSE `zypper`) CJK IME doctor, smart one-stop setup, desktop app compatibility fixer, and lossless rollback CLI.**

[中文文档 (README_ZH.md)](https://github.com/haonan-ai/imedoc/blob/main/README_ZH.md) · [PyPI](https://pypi.org/project/imedoc/) · [Releases (.deb / .pyz)](https://github.com/haonan-ai/imedoc/releases) · [Discussions](https://github.com/haonan-ai/imedoc/discussions) · [Companion: `crispdesk` (HiDPI & CJK Font Doctor)](https://github.com/haonan-ai/crispdesk)

![imedoc local Web UI workbench](https://raw.githubusercontent.com/haonan-ai/imedoc/main/assets/ui-workbench.png)

![imedoc Fcitx5 themes and Sogou .scel dictionary importer](https://raw.githubusercontent.com/haonan-ai/imedoc/main/assets/ui-themes.png)

---

## Why `imedoc`?

Modern open-source Chinese/Japanese/Korean (CJK) input engines on Linux (`Fcitx5`, `Rime`, `rime-ice`, `rime-wanxiang`, `Mozc`, `Hangul`) are already great — yet setting them up cleanly on **Ubuntu 22.04 / 24.04 / 26.04** remains notoriously painful:

- Ubuntu's default `ibus-libpinyin` ships with an outdated dictionary and weak typo/long-sentence accuracy.
- Commercial Linux IMEs (Sogou/Baidu/iFlytek) are largely unmaintained or broken on Wayland; WeChat Input has no official Linux client.
- **GNOME Wayland (Mutter) still does not implement `zwp_input_method_v2`**, so following generic tutorials often leaves users with conflicting `ibus`/`fcitx5`/legacy `fcitx4` daemons, wrong `QT_IM_MODULE=fcitx5` variables (must be `fcitx`), missing `librime-plugin-lua`, and **VS Code / Cursor / Chrome / Obsidian / WeChat / WPS Office** failing to invoke IME or freezing candidate boxes.

`imedoc` bridges that last mile with a **single zero-dependency Python 3 CLI** (`doctor` → `setup` → `fix` → `restore`).

---

## QuickStart (≤ 3 steps)

> Requires **Python 3.10+** (pre-installed on Ubuntu 22.04 / 24.04 / 26.04, Debian 12+, CachyOS, Arch Linux, and Fedora Workstation; zero external pip packages needed).

### 1. Install (Desktop App Menu Icon + CLI)
```bash
# Option A (Ubuntu / Debian beginners): Install the Release .deb — adds 'imedoc IME Doctor' to your App Menu!
sudo apt install ./imedoc_<version>_all.deb

# Option B (Arch / CachyOS / Manjaro): Build & install natively from the Release PKGBUILD
curl -fsSLO https://github.com/haonan-ai/imedoc/releases/latest/download/PKGBUILD && makepkg -si

# Option C (NixOS / Nix Flakes):
nix run github:haonan-ai/imedoc -- ui

# Option D (Zero-pip user-local installer, auto-falls back to China mirrors & adds App Menu icon):
curl -fsSL https://raw.githubusercontent.com/haonan-ai/imedoc/main/install.sh | bash

# Option E (Python / uvx developers): Run instantly or install via pipx / uv
uvx imedoc ui                  # Opens local Web UI workbench (127.0.0.1)
uvx imedoc doctor
pipx install imedoc            # or: uv tool install imedoc
```
You can also run directly from source without installing (`PYTHONPATH=src python3 -m imedoc doctor`) or pin the App Menu shortcut anytime with `imedoc desktop-entry`.

### 2. Diagnose your current system (read-only)
```bash
imedoc doctor
```

### 3. One-command setup (zero manual clicking, auto-fixes apps, lossless rollback)
```bash
# Installs packages + upstream dict + pre-compiles Rime + writes fcitx5/GNOME config + fixes desktop apps
# Add `--mirror auto` in China to auto-probe direct GitHub vs fallback mirrors
imedoc setup --mirror auto

# Composable stack: pick framework + engine + Rime dict (rime-ice / wanxiang / rime-frost) + Full/Double Pinyin
imedoc setup --framework fcitx5 --engine rime --dict rime-frost --schema flypy
# Or launch the interactive terminal wizard / local Web UI (127.0.0.1, zero external requests):
imedoc setup -i
imedoc ui

# Optional: Double Pinyin + Wanxiang open grammar model (CC-BY-4.0) for stronger long-sentence accuracy
imedoc setup --schema flypy --with-grammar

# Optional: Tune HiDPI font, horizontal/vertical layout, fuzzy pinyin, Left Shift, preedit anti-flicker, smart punctuation, or Cloud Pinyin
imedoc tune --layout horizontal --hidpi --font "Noto Sans CJK SC 13" --page-size 7 --hotkey super+space --fuzzy south --shift-behavior commit_code --preedit-mode none --smart-punctuation --cloud-pinyin baidu

# Apply one of 6 built-in minimal Fcitx5 themes (wechat-light/dark, macos-light, nord-dark, catppuccin-mocha, solarized-light)
imedoc theme wechat-light --layout horizontal

# Import & export Sogou (.scel), Baidu (.bdict/.bcd), QQ (.qpyd), or text dictionaries across Rime & Fcitx5 Pinyin
imedoc import-dict ./sogou_terms.scel                       # -> Rime (default)
imedoc import-dict ./baidu_terms.bdict --mode fcitx5-pinyin # -> Fcitx5 built-in Pinyin (.dict)
imedoc export-dict my-words.txt                             # -> Portable UTF-8 export
imedoc dict list

# Add quick custom phrase shortcuts, inspect live status, or audit live running GUI processes & D-Bus IM portals
imedoc phrase add yx me@example.com
imedoc status
imedoc live

# Export & restore your personal IME setup + Rime learned word frequencies across machines (SHA-256 verified)
imedoc dict sync
imedoc bundle export my-ime-backup.tar.gz --sync-rime
imedoc bundle import my-ime-backup.tar.gz

# Keep Rime dictionary up to date later (preserves your custom phrases & settings)
imedoc update

# Undo any fix/tune anytime with byte-exact rollback
imedoc restore latest
```

---

## Real Output Example (Ubuntu 24.04.5 LTS)

```text
====================================================================
  imedoc — Linux IME Health Report
====================================================================

[System Summary]
  OS         : Ubuntu 24.04.5 LTS (x86_64)
  Desktop    : gnome (raw: n/a)
  Session    : x11
  Framework  : ibus (im-config: ibus)
  Daemons    : ibus
  Apps found : 8 tracked CJK-sensitive desktop entries
  Recommended preset for this environment: fcitx5-rime

[Diagnostic Findings]
  [WARN ] IME001 Residual Fcitx 4 config packages left behind (fcitx-bin)
          -> Fix : Clean residual configs: `sudo apt purge fcitx-bin`
  [WARN ] IME003 Only Ubuntu default `ibus-libpinyin` is installed
          -> Fix : Run `imedoc setup --preset fcitx5-rime` to upgrade to a modern Rime/Fcitx5 stack.
  [WARN ] IME013 6 desktop app(s) lack IME compatibility overrides (auto-fixable)
          Affected: WeChat Linux (wechat.desktop), WPS Office (wps-office-*.desktop)...
          -> Fix : Run `imedoc fix --dry-run` to preview safe user-local `.desktop` overrides.
  [INFO ] IME014 Deprecated `~/.pam_environment` file detected
```

---

## Core Features

- **38 Structured Diagnostic Rules (`imedoc doctor [--json] [--markdown] [--html report.html] [--format sarif]`) & Live Status (`imedoc status`)**:
  Detects residual `fcitx4`/`sogoupinyin`, dual IBus/Fcitx5 conflicts & GNOME `ibus-daemon` crash-loops (`IME002`, zero-sudo user systemd drop-in), `im-config` mismatches, GNOME Wayland `input-method-v2` trade-offs, Kimpanel status & disabled `kimpanel` addon (`IME025`), conflicting `*-flags.conf` Wayland Ozone overrides (`IME026`), `classicui` `PerScreenDPI=False` HiDPI candidate-box drift (`IME027`), KDE Plasma 6 `kwinrc` Virtual Keyboard (`IME020`) & legacy global IM banner (`IME022`), invalid `=fcitx5` / `GLFW_IM_MODULE` / `SDL_IM_MODULE` tokens (`IME021`, `IME024`), broken Rime `*.custom.yaml` syntax (`IME023`), strict Snap sandbox bridge (`IME035`), Rime `librime < 1.16` character-by-character cursor editing (`IME036`), visible preedit caret (`IME037`), nested/missing Rime schema files (`IME038`), missing Fcitx5 toolkit frontends, Flatpak/Bottles passthrough (`IME019`), and broken app launchers.
- **Composable Setup, Interactive Wizard & Desktop-Grade Local Web UI (`imedoc setup`, `imedoc ui [--stop]`)**:
  - Pick any combination via `--framework fcitx5|ibus --engine rime|pinyin --dict rime-ice|wanxiang|rime-frost --schema full|flypy|mspy|zrm|sogou`, launch the terminal wizard (`imedoc setup -i`), or use the local-only zero-CDN Web UI (`imedoc ui` on `127.0.0.1`, single-instance App Menu reuse + graceful Quit button & `--stop`).
  - Built-in presets also remain available: `gnome-ibus-rime` (native GNOME Wayland stability), `fcitx5-rime`, `fcitx5-wanxiang`, `fcitx5-frost`, `ibus-frost`, `fcitx5-pinyin`, `ja-mozc`, and `ko-hangul` across `apt`, `pacman`, `dnf`/`rpm-ostree`, and `zypper`.
- **Safe User-Local App Compatibility Fixer (`imedoc fix`, 42 tracked apps)**:
  Automatically scans and patches **42 CJK-sensitive desktop apps** (VS Code deb/Snap/Flathub, Google Antigravity, Cursor, Windsurf, Kiro, Trae, Ghostty, Google Chrome, Chromium, Firefox Snap, GIMP Snap, Microsoft Edge, Brave, Obsidian, SiYuan Note, Apifox, Postman, Discord, Slack, WeChat Linux, QQ Linux, Feishu/Lark, DingTalk, Bilibili, YesPlayMusic, Steam, Typora, Telegram, Zed, Sublime Text, WPS Office, JetBrains IDEs, Flatpak/Bottles, and more) via XDG user-local overrides (`~/.local/share/applications/`), never mutating `/usr/share/applications/` so system upgrades never wipe your fixes.
  - Correctly distinguishes **GNOME Wayland + Fcitx5** (XWayland + IM env vars) vs **KDE/Sway Wayland or GNOME + IBus** (native `--enable-wayland-ime --wayland-text-input-version=3`).
  - Strictly idempotent: running `imedoc fix` twice produces zero duplicate flags.
- **HiDPI / Layout / Hotkey Tuner & Dictionary Updater (`imedoc tune`, `imedoc update`)**:
  Tune horizontal/vertical candidate layout, HiDPI scaling (`PerScreenDPI=True`), font size, page size, Double Pinyin schemas (`--schema flypy|mspy|zrm|sogou`), Wanxiang open grammar model (`--with-grammar`), and IDE-safe toggle hotkeys (`--hotkey super+space`), plus safe upstream dictionary updates that preserve your custom phrases.
- **Atomic Backup & SHA-256 Verified Rollback (`imedoc restore`)**:
  Every fix creates a timestamped snapshot in `~/.local/state/imedoc/backups/` with SHA-256 checksums so `imedoc restore latest` restores modified files byte-for-byte and removes newly created overrides.
- **Bilingual CLI**: Auto-detects `LANG` or switch explicitly with `--lang en` / `--lang zh`.

---

## Comparison with Alternatives

| Tool | Diagnoses Env & App Bugs | Smart GNOME/KDE Wayland Selection | Auto-Fixes VS Code / Chrome / WeChat / WPS | Unified Diff `--dry-run` & Rollback | Zero External Deps |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`imedoc`** | **Yes (38 rules + JSON/MD/HTML/SARIF)** | **Yes** | **Yes (42+ apps + any strict Snap / Flatpak / Bottles)** | **Yes (SHA-256 + gsettings)** | **Yes** |
| `fcitx5-diagnose` | Text dump only | No | No | No | Yes |
| `oh-my-rime` | Rime config only | No | No | No | No |
| `rime-auto-deploy` | No (last update 2024) | No | No | No | No (Ruby) |
| One-off bash scripts | No | Hardcoded Fcitx5 | Rarely / mutates `/usr` | No | Yes |

---

## Feedback & Contributing

Hit a desktop app, Wayland compositor, or Linux distro that `imedoc` doesn't cover yet?
- **Bug / Missing App**: Run `imedoc doctor --json` and paste it into a [GitHub Issue](https://github.com/haonan-ai/imedoc/issues/new/choose).
- **Questions / Ideas**: Start a thread in [GitHub Discussions](https://github.com/haonan-ai/imedoc/discussions).

---

## Linux Desktop Day-1 Companion Tools

- **[`crispdesk`](https://github.com/haonan-ai/crispdesk)** — Zero-dependency Linux HiDPI fractional scaling & CJK font rendering doctor (31 rules across 28 apps, Chromium 140+ native Wayland version detection, `crispdesk ui` local Web UI, offline `calc` scaling planner, 1px sharpness check card, SHA-256 rollback).
- **[`dualbootdoc`](https://github.com/haonan-ai/dualbootdoc)** — Zero-dependency Windows + Linux dual-boot & laptop sleep/wake health doctor (27 read-only rules: 8h clock drift, NTFS Fast Startup lock, BitLocker, GRUB/`systemd-boot`/UEFI `BootOrder`, Bluetooth re-pair, `s2idle`/lid-switch/NVIDIA suspend) + safe Windows `.reg` generator.

---

## License & Upstream Transparency

- **`imedoc` itself is licensed under the [MIT License](https://github.com/haonan-ai/imedoc/blob/main/LICENSE).**
- `imedoc` **never bundles** third-party GPL dictionaries, CC-BY models, or proprietary commercial binaries/weights (such as Sogou or WeChat IME binaries).
- During `imedoc setup`, system packages are installed via your distribution's official `apt` repositories, and open-source Rime schemas (`iDvel/rime-ice` [GPL-3.0], `amzxyz/rime_wanxiang` [CC-BY-4.0]) are cloned directly from their official upstream repositories with explicit attribution shown beforehand.
