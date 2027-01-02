# Changelog

All notable changes to `imedoc` will be documented in this file.

## [0.38.0] - 2027-01-02

### Added
- **Rime Nested / Missing Schema Detector (`IME038`, `probe.py`, `doctor.py`)**: Parses `default.custom.yaml` / `default.yaml` `schema_list` entries and checks whether each `<schema>.schema.yaml` exists in the Rime root or `/usr/share/rime-data/`. Catches both missing schemas and the common nested-subfolder extraction trap (e.g. `rime/rime-ice/rime_ice.schema.yaml`), which causes typing to output only underlined Latin letters with no Chinese candidates.
- **Desktop Single-Instance UI Lifecycle & Graceful Quit (`webui.py`, `cli.py`, `ui_assets/`)**:
  - `imedoc ui` now records a `0600` loopback state file (`~/.cache/imedoc/ui-server.json`) and reuses an already-running same-version instance via `GET /api/health` when launched repeatedly from the desktop App Menu (preventing orphan background processes; override with `--new-instance`).
  - Added CSRF-protected `POST /api/shutdown` (refuses with `409 Conflict` while a graphical setup job is running), `imedoc ui --stop`, `SIGTERM` cleanup, and a bilingual **Quit Panel / 退出面板** button in the sidebar footer.

### Fixed
- **GNOME Empty `input-sources` Ghost Auto-Fix Count (`tuner.py`)**: `apply_gnome_input_sources()` now returns `(False, "")` when `gsettings` reports no `org.gnome.desktop.input-sources` entries (e.g. uninitialized dconf or sandboxed sessions), preventing the Web UI Overview banner from remaining stuck at `1 auto-fixable issue` after applying all fixes.

## [0.37.2] - 2027-01-02

### Fixed
- **Graphical Setup Completion Polling (`ui_assets/app.js`)**: Fixed `pollSetupJob()` checking `job.status === "done"` instead of `"succeeded"` (emitted by `job_runner.py`), which caused the Web UI setup button to stay disabled and keep polling after a successful graphical install.
- **Live Overview Sync After Tuning (`ui_assets/app.js`)**: `applyTuneInstant()` now refreshes both `/api/status` and `/api/doctor` so fixing `IME032`/`IME034`/`IME036`/`IME037` from Appearance & Habits updates the Overview findings and sidebar badge immediately.
- **Theme Fidelity & Non-Destructive `PerScreenDPI` (`themes.py`, `tuner.py`)**:
  - `plan_theme_actions()` now defaults to `per_screen_dpi=None` (preventing Web UI theme clicks from overwriting a user's `PerScreenDPI=False`) and sets `UseAccentColor=False` so GNOME/KDE accent colors (e.g. Ubuntu Orange) don't override WeChat Green / macOS Blue / Nord / Catppuccin highlight colors.
  - `patch_classicui_conf(theme=...)` now updates both `Theme` and `DarkTheme` so `imedoc tune --theme` works in Dark Mode too.
- **Complete Settings Readback & Zero Redundant Reloads (`status.py`, `webui.py`, `cli.py`, `tuner.py`)**:
  - `_read_active_fcitx5_theme()` now unquotes `Theme="..."`; `read_current_settings()` now maps all `rime_frost_*` schemas plus Fcitx5 Pinyin `PinyinJiajia` & `GB Standard`.
  - Removed duplicate `rime_deployer` / `fcitx5-remote -r` invocations after `apply_fixes()` and switched `fcitx5-pinyin` dict imports and `update_rime_dictionary()` to D-Bus `reload_fcitx5_live()`.

## [0.37.1] - 2027-01-02

### Fixed
- **Live Fcitx5 Addon Config Hot-Reload & Rime In-Memory Deploy (`fixer.py`, `backup.py`, `bundle.py`, `setup_flow.py`)**:
  - Previously, calling only `fcitx5-remote -r` (`ReloadConfig`) only reloaded `~/.config/fcitx5/config` and silently ignored changes to `~/.config/fcitx5/conf/{rime,classicui,pinyin,punctuation,cloudpinyin}.conf` and freshly built Rime schemas until the user restarted Fcitx5 or logged out.
  - Added `reload_fcitx5_live()` calling D-Bus `org.fcitx.Fcitx.Controller1.ReloadAddonConfig` for every touched addon (themes/layout/font/preedit/punctuation/cloudpinyin) plus `SetConfig("fcitx://config/addon/rime/deploy")` for instant zero-restart Rime reload across `fix`, `tune`, `theme`, `restore`/Undo, and `bundle import`.
- **Unpin Inline Preedit Vertical Caret (`tuner.py`, `status.py`)**:
  - Changed `PreeditCursorPositionAtBeginning` from `True` to `False` in `patch_fcitx5_rime_conf` & `patch_fcitx5_pinyin_conf` so even users who explicitly choose inline `Composing text` preedit no longer have their vertical cursor `|` frozen at index 0 while pressing `←`/`→`.
  - Updated `_parse_flat_ini` in `status.py` to unquote `fcitx5-configtool` values such as `PreeditMode="Do not show"`.

## [0.37.0] - 2027-01-02

### Added
- **Rime Left/Right Character-by-Character Cursor Editing Fix (`IME036`, `tuner.py`, `doctor.py`, `fixer.py`, `status.py`, `cli.py`, `webui.py`)**:
  - Diagnoses why pressing `←`/`→` inside a pinyin string (e.g. fixing a typo in `weishenm`) jumps whole syllables on Ubuntu 24.04 / Debian (`librime 1.10.0 < 1.16.0`): upstream `rime-ice` uses `left_by_char_no_loop` in `default.yaml`, which older `librime` neither supports nor inherits into schemas.
  - `imedoc fix` / Web UI now patches the active user `<schema>.custom.yaml` with `navigator/bindings/Left: left_by_char`, `Right: right_by_char`, `Shift+Left: left_by_syllable`, `Shift+Right: right_by_syllable` (zero Git conflict, fully reversible), and automatically runs `rime_deployer --build` + `fcitx5-remote -r`.
  - Added `--cursor-nav {char,syllable}` to `imedoc tune`, `--no-rime` to `imedoc fix`, real on-disk `cursor_nav` readback in `read_current_settings()`, and a bilingual `按字母逐字 / 按音节跳转` segmented control in Web UI `外观与习惯`.
- **Fcitx5-Rime Visible Preedit Cursor Popup Default (`IME037`, `doctor.py`, `fixer.py`)**:
  - Detects active Rime setups without an explicit `PreeditMode=` in `~/.config/fcitx5/conf/rime.conf` (where default inline preedit hides the edit caret `|` inside Chrome/Electron/VS Code/terminals) and offers one-click switch to `PreeditMode=Do not show` (renders pinyin + crisp caret inside Fcitx5's own popup) while strictly respecting any explicit user `PreeditMode` choice.

## [0.36.0] - 2027-01-02

### Added
- **Zero-Sudo Auto-Fix for Ubuntu GNOME `ibus-daemon` Crash-Loop (`IME002`, `fixer.py`, `doctor.py`, `backup.py`, `bundle.py`)**:
  - When Fcitx5 is active on GNOME while `org.freedesktop.IBus.session.GNOME.service` repeatedly fails to claim `org.freedesktop.IBus` and crash-loops every 90s, `imedoc fix` / Web UI now writes a user-level systemd drop-in (`~/.config/systemd/user/org.freedesktop.IBus.session.GNOME.service.d/imedoc-fcitx5.conf` with `ConditionPathExists=!/usr/bin/fcitx5`), reloads systemd, and immediately stops the conflicting IBus unit — 100% user-space, zero `sudo`, and fully reversible via `imedoc restore` or Toast Undo.
- **Generic Strict-Snap Auto-Discovery & One-Click Portal Bridge (`IME035`, `probe.py`, `apps.py`, `doctor.py`)**:
  - Dynamically discovers any non-system user strict-confinement Snap GUI app (such as `LosslessCut`, `Spotify`, `Telegram`, `DBeaver`, etc., not just the 42 curated apps) so every strict Snap appears in `imedoc apps` / Web UI `应用兼容` and auto-fixes in one click with `GTK_IM_MODULE=ibus IBUS_USE_PORTAL=1 XMODIFIERS=@im=fcitx`, clearing `IME035` cleanly.

## [0.35.1] - 2027-01-02

### Fixed
- **Clean-Runner CI Isolation (`tests/test_v0350_settings_readback_and_ux.py`)**: Use a deterministic Fcitx5 stub probe in `test_per_category_fix_only_touches_requested_category` so tests pass cleanly on minimal CI runners without host `fcitx5` installed.

## [0.35.0] - 2027-01-02

### Fixed & Improved
- **Full-Stack Web UI Reliability & State-Sync Overhaul (`src/imedoc/status.py`, `src/imedoc/webui.py`, `src/imedoc/ui_assets/`)**:
  - **Real On-Disk Settings Readback**: Added `read_current_settings()` to `status.py` (`/api/status`) parsing actual `classicui.conf`, `fcitx5/config`, `rime.conf`, `pinyin.conf`, `punctuation.conf`, `cloudpinyin.conf`, and Rime `*.custom.yaml` so every switch, slider, dropdown, segmented toggle, and fuzzy chip on the Appearance & Habits page accurately reflects real user config across page reloads and Undo rollbacks.
  - **Non-Destructive Theme Switching & Clean Hover Preview**: Clicking a theme card now applies ONLY `theme_id` without overwriting user font size or horizontal/vertical layout; hovering previews in the floating stage and restores cleanly on mouseleave, with only the active theme highlighted.
  - **Per-Category Single-Row Fixes & Clear Multi-Component App Labels**: `POST /api/fix/apply` now accepts `category` so clicking a single row's Fix button only modifies that category (`IME013` also links straight to Apps); `WPS Office` components now display distinct labels (`WPS Office · 表格 (ET)`, `PDF`, `演示 (WPP)`, `文字 (WPS)`, `综合主入口`).
  - **Complete 100% Bilingual (`中文` / `EN`) UI Coverage**: Every heading, button, option, and placeholder across all 7 views now translates cleanly with zero leftover strings.
  - **UX Polish**: Added file clear buttons for Dict/Bundle dropzones, automatic dropzone reset after import, live mirror probe latency output, bidirectional Setup preset highlight sync, and full cross-view refresh on Toast Undo.

## [0.34.1] - 2027-01-02

### Fixed
- **Fix Web UI One-Click Action Mismatch for `IME032` & `IME034` (`src/imedoc/webui.py`, `src/imedoc/ui_assets/app.js`)**:
  - Previously, optional tune findings (`IME032` Rime-Ice long-tail dict slimming and `IME034` `Ctrl+Space` IDE conflict) were marked `auto_fixable=True` and wired to `/api/fix/apply` (`plan_fixes`), causing clicking "Fix" to report "no fixes needed".
  - Wired `slim_rime_ice` into `/api/tune/apply` & `/api/tune/preview`, exposed accurate `fix_action_count` from `/api/doctor`, gave `IME032` a real working **「一键精简词库」** button and `IME034` a real working **「改为 Super+Space」** button (both with SHA-256 backup + Toast Undo), and fixed the Overview Hero Banner to accurately reflect manual warnings/errors when `fix_action_count == 0`.

## [0.34.0] - 2027-01-02

### Changed
- **Complete `imedoc ui` v2 Visual & UX Redesign (Libadwaita + Linear + LocalSend Grade, Still Zero Dependencies)**:
  - Replaced the crowded 6-tab developer-console layout with a clean **left-sidebar navigation + centered single-column workspace** (`概览与体检` / `外观与习惯` / `词库与短语` / `应用兼容` / `安装与迁移` + `打字测试` & `进阶排障`), responsive on narrow screens.
  - Added **auto/manual Light & Dark mode**, progressive disclosure (plain-language issue titles up front; rule IDs, paths, diffs & CLI commands tucked into expandable technical drawers), **click-to-apply Fcitx5 theme gallery** with live floating candidate stage and `使用中` active badge, **instant-apply typing habits** (boxed list rows, native toggle switches, segmented controls, fuzzy pinyin chips), **LocalSend-style drag-and-drop upload zones** for `.scel`/`.bdict`/`.qpyd`/`.txt` dicts and `.tar.gz` bundles, and **global bottom-right Toast notifications with inline one-click「撤销 (Undo)」** wired directly to SHA-256 rollback snapshots.
  - Added `POST /api/dict/sync` (lock-safe Rime frequency sync) and `POST /api/dict/export` (one-click personal dictionary download), plus `font` support in `/api/tune/apply`.
  - Refactored the 1,988-line monolithic `webui.py` into clean modular assets under `src/imedoc/ui_assets/` (`index.html`, `styles.css`, `app.js`) loaded via `importlib.resources` (100% compatible with wheel, sdist, `.deb`, `.pyz`, and `install.sh`).

## [0.33.0] - 2027-01-02

### Added
- **Lock-Safe Rime Personal Word-Frequency Sync & Cross-Machine Migration (`imedoc dict sync`, `imedoc bundle export --sync-rime`, `imedoc ui`)**:
  - Added `sync_rime_userdb()` in `src/imedoc/bundle.py` and `imedoc dict sync [--framework fcitx5|ibus] [--json]` to dump Rime LevelDB learned word frequencies into portable `sync/*/*.userdb.txt` files via `rime_dict_manager -s`.
  - Automatically falls back to a lock-safe shadow copy (`*.userdb/` sans `LOCK` into a temporary staging dir) when a live `fcitx5`/`ibus` daemon holds the LevelDB `LOCK` (`Resource temporarily unavailable`), capturing the latest learned frequencies without stopping or restarting the active input method.
  - Updated `collect_bundle_paths()`, `export_bundle(..., sync_rime=True)`, `import_bundle()`, and `imedoc ui` (`POST /api/bundle/export`) to package `sync/*/*.userdb.txt` (never clobbering destination `installation.yaml`) and automatically merge imported frequencies into the target machine's LevelDB via `rime_dict_manager -r`.

## [0.32.0] - 2027-01-02

### Fixed
- **Complete Cross-Machine Bundle Coverage & Tar-Bomb Defense (`src/imedoc/bundle.py`)**:
  - Fixed `collect_bundle_paths()` to bundle `~/.config/environment.d/60-imedoc.conf` (matching `imedoc fix`), `~/.config/autostart/fcitx5.desktop`, `~/.local/share/fcitx5/pinyin/dictionaries/imedoc_*.dict` (Fcitx5 built-in Pinyin binary dicts), `~/.local/share/flatpak/overrides/global`, and `IBUS_USE_PORTAL` strict-Snap `.desktop` overrides.
  - Added a `32 MiB` decompressed tar-bomb ceiling in `inspect_bundle()`, real-`$HOME` guard on `fcitx5-remote -r` during `import_bundle()`, and adversarial binary fuzzing coverage across `.scel`, `.bdict`, and `.qpyd` parsers (`tests/test_v0320_bundle_complete_and_fuzz.py`).

## [0.31.0] - 2027-01-02

### Added
- **Live Process & D-Bus IM Portal Forensic Inspector (`imedoc live [--json]` + `imedoc ui` `/api/live`)**:
  - Queries session D-Bus (`org.fcitx.Fcitx5`, `org.freedesktop.portal.Fcitx`, `org.freedesktop.portal.IBus`, `org.freedesktop.IBus`) to detect live D-Bus portal hijacks (e.g., `ibus-daemon` stealing `org.freedesktop.portal.IBus` from `fcitx5`).
  - Audits `systemd --user show-environment` against the active stack to detect post-fix session drift (telling users when configs are fixed and only re-login is needed).
  - Inspects user-owned running GUI apps via `/proc/<pid>/environ` and `cmdline` (strictly whitelisting IME/display keys — zero secrets read, skipping headless CLIs and Chromium/Electron helper subprocesses) to flag live Snap/Flatpak/Electron apps running with stale or invalid IM env vars/flags.

### Fixed
- **Clean-Room CI Test Isolation (`tests/test_v0300_fcitx5_daily_tuner.py`)**: Replaced host `SystemProbe` with deterministic `make_ubuntu_probe` so Fcitx5 daily-driver tuner Web UI tests pass identically on clean CI runners without `fcitx5` installed.

## [0.30.0] - 2027-01-02

### Added
- **Fcitx5 Daily-Driver Tuner & Built-in Pinyin Parity (`imedoc tune` + `imedoc ui`)** (all INI keys verified against upstream `fcitx5-rime` & `fcitx5-chinese-addons` C++ headers):
  - **Preedit Anti-Flicker (`--preedit-mode none|composing|preview`)**: Patches `PreeditMode` & `PreeditCursorPositionAtBeginning=True` in `~/.config/fcitx5/conf/rime.conf` and `pinyin.conf` to stop embedded preedit cursor jumping in Electron, JetBrains, WeChat, and WPS.
  - **Smart Half-Width Punctuation (`--smart-punctuation` / `--no-smart-punctuation`)**: Patches `HalfWidthPuncAfterLetterOrNumber` in `~/.config/fcitx5/conf/punctuation.conf` so typing `3.14` or `https://` stays half-width in Chinese mode.
  - **Cloud Pinyin China/Privacy Switch (`--cloud-pinyin off|baidu|google`)**: Patches `CloudPinyinEnabled` in `pinyin.conf` and `Backend=Baidu|Google` in `cloudpinyin.conf` (preventing China `GoogleCN` candidate stalls or disabling cloud lookups entirely for privacy).
  - **Fcitx5 Built-in Pinyin Parity**: Mirrors `--schema` (`ShuangpinProfile`), `--fuzzy` (`[Fuzzy]`), and `--page-size` (`PageSize`) into `~/.config/fcitx5/conf/pinyin.conf` for users running Fcitx5 built-in Pinyin/Shuangpin without Rime.

### Fixed
- **Combined `--schema` + `--fuzzy` First-Run Patch**: When switching Rime schema and enabling fuzzy pinyin in the same `imedoc tune` command before `default.custom.yaml` exists, `plan_tune_actions()` now patches both the base schema and the newly selected schema in one pass instead of requiring a second run.

## [0.29.0] - 2027-01-02

### Added
- **Universal Binary Dictionary Engine — Baidu `.bdict`/`.bcd` + QQ Pinyin `.qpyd` + `imedoc export-dict`**:
  - Added pure-stdlib binary parsers for **Baidu Pinyin `.bdict`/`.bcd`** (`bipt` header, Chinese shengmu/yunmu index table + `0xFF` ASCII + English + Mixed sections) and **QQ Pinyin `.qpyd`** (`0x09a61e7d` header, UTF-16LE metadata, zlib-decompressed 10-byte index records with 64 MiB zip-bomb safety ceiling), verified against ~30,000 real production dictionary entries.
  - Added **`imedoc export-dict [OUTPUT] [--source all|rime|phrases|fcitx5-pinyin] [--format text|rime-yaml]`** to export user Rime tables, `custom_phrase.txt`, and/or Fcitx5 Pinyin binary `.dict` files (via `libime_pinyindict -d`) to portable UTF-8 text or Rime YAML.
  - Unified `parse_dictionary_bytes()` across CLI `imedoc import-dict` and `imedoc ui` (`accept=".scel,.bdict,.bcd,.qpyd,.txt,.yaml"`).
- **`imedoc ui` Pro Desktop Workbench Upgrade**:
  - Added `GET /api/status`, `GET /api/apps`, `POST /api/apps/fix`, and `POST /api/dict/update`.
  - Added Live Runtime Status & 1-click upstream Rime dictionary update strip (`#status-strip` + `#btn-update-rime`), a visual **Detected Desktop Apps Compatibility Matrix** (`#apps-matrix` showing `Snap 严格沙箱` / `Snap Classic` / `原生` badges and per-app 1-click Fix buttons), and **Live Theme Preview Controls** (horizontal/vertical orientation & `11–18 pt` font-size slider updating all 6 candidate-box cards live before applying).

## [0.28.0] - 2027-01-02

### Added
- **Strict Snap Fcitx5-IBus Portal Auto-Fix (`imedoc fix` + `IME035`) & Firefox/GIMP Snap Support (40 → 42 Tracked Apps)**:
  - Detects Snap `confinement` (`strict` vs `classic`) directly from `/snap/<name>/current/meta/snap.yaml` (keeping classic Snaps like VS Code untouched and preventing false positives).
  - For strict-confinement Snap apps (Firefox, Chromium, Obsidian, Slack, Discord, Brave, Postman, Signal, GIMP) under Fcitx5 on X11 or GNOME Wayland, `imedoc fix` now automatically writes user-local `.desktop` overrides with `GTK_IM_MODULE=ibus IBUS_USE_PORTAL=1 XMODIFIERS=@im=fcitx` so strict Snaps route cleanly through Snap AppArmor's permitted `org.freedesktop.portal.IBus` directly into Fcitx5's built-in `libibusfrontend.so` (and leaves non-Snap `.deb`/RPM/Arch/Flatpak Firefox & GIMP untouched).
  - Upgraded `IME035` to `auto_fixable=True` when tracked strict Snaps are unpatched and to clear automatically once `imedoc fix` patches them.

## [0.27.0] - 2027-01-02

### Added
- **`IME035`: Strict Snap Sandbox + Fcitx5 GTK/Qt Compatibility Detector** (inspired by real Ubuntu user feedback on Xiaohongshu): Scans `/var/lib/snapd/desktop/applications/` for user-facing Snap apps (ignoring Ubuntu system snaps) and flags Fcitx5 environments on X11 / GNOME Wayland / forced `GTK_IM_MODULE=fcitx` where strict Snap runtimes lack `im-fcitx5.so`, guiding users to `imedoc fix` (Electron/Chromium Snaps), Fcitx5's `GTK_IM_MODULE=ibus` bridge, or native `.deb`/Flatpak builds while staying silent on IBus and clean native Wayland `text-input-v3` stacks.

## [0.26.0] - 2027-01-02

### Added
- **`IME033`: Ghostty & Zed Wayland/X11 CJK IME Diagnostic Rule** (contributed by `@Elementhydrogen` in PR #5, closes #2): Read-only stdlib JSONC & Ghostty config parser catching unsupported `gtk-im-module` inside `~/.config/ghostty/config`, misconfigured GTK 4 `~/.config/gtk-4.0/settings.ini`, and conflicting IM env variables in Ghostty `env =` or Zed `terminal.env` while staying silent on clean GNOME Wayland / X11 / native `text-input-v3` configs.
- **Sogou `.scel` / Text Dict → Fcitx5 Built-in Pinyin Binary `.dict` Importer (`imedoc import-dict --mode fcitx5-pinyin` + `imedoc ui`)**: Compiles Sogou `.scel` cell dictionaries and Baidu/QQ/WeChat text exports directly into native `~/.local/share/fcitx5/pinyin/dictionaries/imedoc_*.dict` binaries via `libime_pinyindict` (with distro-aware install hints when `libime-bin`/`libime` is absent, SHA-256 rollback, and unified `imedoc dict list|remove` management alongside Rime tables).

## [0.25.0] - 2027-01-02

### Added
- **Fast Live Runtime Dashboard (`imedoc status [--json]`)**: One-screen non-blocking (`<1.5s`) overview of active desktop/session, live engine (`fcitx5-remote -n` / `ibus engine`), Rime family/schema/compiled freshness, active theme, trigger hotkeys, imported dictionaries, custom phrase count, patched apps, desktop icon state, and backup snapshots.
- **Lossless Rime Custom Phrase Shortcut Manager (`imedoc phrase list|add|remove` + `imedoc ui`)**: Manage quick typing expansions (`yx` → email, `dz` → address, etc.) in `custom_phrase.txt` with TAB-safe formatting, SHA-256 rollback, and preservation of `# >>> imedoc-import:` dictionary blocks, available in both CLI and `imedoc ui`.
- **Rime Fuzzy Pinyin & Left-Shift Switch Tuning (`imedoc tune --fuzzy / --shift-behavior` + `imedoc ui`)**: Supports all 8 standard Chinese fuzzy pairs (`zh-z`, `ch-c`, `sh-s`, `l-n`, `f-h`, `an-ang`, `en-eng`, `in-ing`, plus `south`/`all`/`none` presets) via an idempotent `# >>> imedoc-fuzzy` `speller/algebra/+` patch, and Left Shift English-switch behavior (`commit_code` / `inline_ascii` / `clear` / `noop`) in both CLI and `imedoc ui`.
- **Imported Dictionary Manager (`imedoc dict list|remove` + `imedoc ui`)**: Lists all `imedoc_*.dict.yaml` user tables with entry counts/sizes and removes any table cleanly (rebuilding `imedoc_merged.dict.yaml` with SHA-256 rollback snapshot and Rime redeployment).
- **6 Built-in Minimal Fcitx5 Themes**: Added `catppuccin-mocha` (dark pastel) and `solarized-light` (warm eye-care) alongside `wechat-light`, `wechat-dark`, `macos-light`, and `nord-dark` in a balanced 3×2 gallery.
- **Expanded App Compatibility Registry (34 → 40 Tracked Apps)**: Added SiYuan Note (思源笔记), Apifox, Postman, Bilibili Desktop, YesPlayMusic / NetEase Cloud Music, and Steam.

### Fixed
- **Slim-Safe & Mirror-Aware `imedoc update`**: `update_rime_dictionary()` now protects `imedoc_*.dict.yaml` in its SHA-256 backup, automatically detects `--slim-rime-ice` edits on `rime_ice.dict.yaml` before `git pull --ff-only` (preventing merge conflicts) and re-applies slimming afterward, and supports `--mirror auto` fallback when GitHub direct pull fails.
- **Clean Rime Redeploy & Web UI Socket Hygiene**: Unified `redeploy_rime_if_available()` with quiet output capture, timeouts, and real-`$HOME` guard (so `--home` dry sandboxes never reload host Fcitx5), and wrapped Web UI socket writes to ignore benign `BrokenPipeError` / `ConnectionResetError` on tab close.

## [0.24.0] - 2027-01-02

### Added
- **Zero-Terminal Graphical Setup Runner (`src/imedoc/job_runner.py` + `imedoc ui`)**: Added 1-click in-UI installation directly inside the Setup Wizard tab with single-prompt Polkit (`pkexec`) privilege batching (collapsing consecutive `apt`/`pacman`/`dnf`/`zypper` steps into ONE native OS password prompt via `shlex.join`), live progress bar, step checklist, real-time streaming log viewer, automatic China-mirror fallback on clone/download failure, post-setup auto-fix for 34 desktop apps, SHA-256 pre-setup snapshot, concurrency guard (`409 Conflict`), and cancellation (`POST /api/setup/cancel/<id>`).
- **Beginner Quick-Action Hero Card & UI Cross-Machine Bundle Export/Import**: Upgraded `imedoc ui` with a guided quick-action header banner (auto-syncing recommended framework) and 1-click browser `.tar.gz` bundle export/inspect/import (`POST /api/bundle/export`, `POST /api/bundle/import`) right inside the Snapshots & Migration tab.
- **NixOS / Home Manager Native Flake (`flake.nix`)**: Enables zero-setup `nix run github:haonan-ai/imedoc` (including SVG icon & `.desktop` app launcher).
- **Visual Documentation**: Added clean 2× DPI screenshots of the local `imedoc ui` workbench and Fcitx5 theme / Sogou `.scel` importer directly in `README.md` and `README_ZH.md`.

### Fixed
- **Corrupt Archive Error Handling (`src/imedoc/bundle.py`)**: Wrapped `tarfile.TarError` and JSON decode errors in `inspect_bundle()` into clean `ValueError` diagnostics (HTTP `400` in Web UI, exit `1` in CLI).
- **UI Layout Polish (`src/imedoc/webui.py`)**: Fixed `<a class="btn">` button styling on light theme, aligned all 4 Fcitx5 theme preview cards cleanly along the bottom edge, and balanced the environment summary grid to 6 symmetrical cards.

## [0.23.0] - 2027-01-02

### Added
- **Arch / CachyOS / Manjaro Native AUR Packaging (`packaging/aur/PKGBUILD`, `.SRCINFO`, `scripts/build_aur.py`)**: Ships Arch Packaging Guidelines-compliant `PKGBUILD` and `.SRCINFO` (installing the wheel, MIT license, SVG icon, and XDG `.desktop` menu launcher), automatically generated with exact sdist `sha256sums` and attached to every GitHub Release.
- **Real Multi-Distro Container CI Matrix (`ubuntu:24.04`, `archlinux:latest`, `fedora:41`)**: Upgraded GitHub Actions `CI` to run live Docker container end-to-end smoke checks across official Ubuntu 24.04 (real `apt-get install ./dist/imedoc_*_all.deb` + `.desktop`/SVG verification), Arch Linux (`pacman -S` plan + `PKGBUILD` syntax check), and Fedora 41 (`dnf install` plan).
- **Complete sdist Packaging (`MANIFEST.in`)**: Ensures `assets/imedoc.svg` and bilingual docs are bundled cleanly inside source distributions for downstream distro packagers (AUR/RPM/Nix).

## [0.22.0] - 2027-01-02

### Added
- **Lossless Windows-to-Linux Dictionary Importer (`imedoc import-dict`)**: Pure-stdlib binary parser for Sogou `.scel` cell dictionaries (UTF-16LE metadata, pinyin table, and word frequency decoding) plus Sogou/Baidu/QQ/WeChat text exports (UTF-8/UTF-16/GB18030) and Rime `.dict.yaml`. Automatically deduplicates and wires imported dictionaries via a conflict-free `imedoc_merged.dict.yaml` wrapper (preserving upstream `rime-ice`/`wanxiang`/`rime-frost` Git updates) or `custom_phrase.txt`, with SHA-256 rollback and automatic Rime redeployment.
- **Built-in Minimal Fcitx5 ClassicUI Themes (`imedoc theme`)**: Ships 4 original MIT-licensed, HiDPI-aware (`ScaleWithDPI=True`) themes (`wechat-light`, `wechat-dark`, `macos-light`, `nord-dark`) with 1-click CLI and live visual candidate-box preview cards inside `imedoc ui` plus SHA-256 rollback.
- **Portable Cross-Machine Config Bundles (`imedoc bundle export|inspect|import`)**: Packages user-owned Fcitx5 configs, custom themes, Rime `*.custom.yaml` / `imedoc_*.dict.yaml` / `custom_phrase.txt`, and IME `.desktop` overrides into a SHA-256 manifest-verified `.tar.gz` archive with path-traversal/symlink rejection and pre-import rollback snapshot.
- **`imedoc ui` Themes & Dict Migration Tab**: Added live visual Fcitx5 candidate-box theme gallery + drag/select `.scel`/text offline dictionary importer directly in the local Web UI.

## [0.21.0] - 2027-01-02

### Added
- **Native Linux Desktop App Menu Integration (`imedoc desktop-entry` + `.deb` + `install.sh`)**: Ships a clean vector SVG icon (`assets/imedoc.svg`) and XDG `.desktop` launcher (`imedoc 输入法医生` / `imedoc IME Doctor`) that launches the local Web UI workbench directly from GNOME/KDE/XFCE application menus without opening a terminal. Automatically bundled into release `.deb` packages (with `postinst`/`postrm` cache refresh hooks) and installed by `install.sh`.
- **China-Friendly Auto-Mirror Probing & Fallback (`--mirror auto` + `install.sh`)**: Added `probe_best_mirror()` and `--mirror auto` to `imedoc setup` (fast-pathing direct GitHub when responsive and automatically falling back to reachable mirrors like `gh-proxy.com` / `ghfast.top` / `kkgithub.com` on failure), plus automatic mirror fallback in `install.sh` (`IMEDOC_MIRROR=auto`).
- **Upgraded `imedoc ui` Workbench with Live IME Typing Sandbox**: Added a zero-upload local **Typing & Candidate-Box Verification Sandbox** tab (live `compositionstart`/`compositionupdate`/`compositionend` telemetry, CJK character counter, hotkey readout, simplified Chinese variant glyph & Color Emoji visual check), 1-click **Mirror Speed Probe** button, 1-click **App Menu Icon** install/remove toggle, and inline SVG favicon.

## [0.20.0] - 2027-01-02

### Added
- **SARIF 2.1.0 output (`imedoc doctor --format sarif`)** (contributed by `@RITWIKGUPTA-AI` in PR #4, closes #3): Emits SARIF 2.1.0 JSON with deduplicated rule definitions, severity mapping, fix hints, and `$HOME` / `--home` path redaction for CI and editor integrations.

## [0.19.0] - 2027-01-02

### Added
- **`IME034`: Fcitx5 `Control+space` vs IDE autocomplete hotkey conflict detector**: Parses `[Hotkey/TriggerKeys]` from `~/.config/fcitx5/config` and flags `Control+space` when VS Code / Cursor / JetBrains / Windsurf / Zed / Kiro / Trae are installed, pointing directly to lossless `imedoc tune --hotkey super+space` with SHA-256 rollback.

## [0.18.0] - 2027-01-01

### Added
- **`IME032`: Heavy `rime-ice` (雾凇拼音) long-tail dictionary detector**: Detects active `cn_dicts/tencent` and `cn_dicts/others` imports in `rime_ice.dict.yaml` that slow down Rime deployment and inflate memory usage.
- **Lossless one-command Rime-Ice slimming (`imedoc tune --slim-rime-ice`)**: Idempotently comments out heavy long-tail tables while keeping core `8105` + `base` + `ext` vocabulary, backed by SHA-256 snapshot rollback (`imedoc restore latest`).

## [0.17.0] - 2026-12-31

### Added
- **`IME030`: Stale `~/.xinputrc` (`im-config`) conflict detector**: Inspects `~/.xinputrc` for `run_im ibus` / `run_im fcitx` (Fcitx 4) conflicting with the active `fcitx5` / `ibus` stack and provides exact `im-config -n <fw>` cleanup commands.
- **`IME031`: Kitty & WezTerm CJK IME trap detector**: Flags explicit `use_ime = false` in `~/.config/wezterm/wezterm.lua` / `~/.wezterm.lua` (ignoring `--` Lua comments) and missing `GLFW_IM_MODULE=ibus` for Kitty on X11 sessions (even when using Fcitx5 via its IBus portal).

## [0.16.0] - 2026-12-31

### Added
- **`IME028`: Stale/un-redeployed Rime `*.custom.yaml` detector**: Automatically compares `*.custom.yaml` mtimes against `build/*.yaml` inside `~/.local/share/fcitx5/rime` and `~/.config/ibus/rime` (or flags missing `build/`), catching the #1 reason edited Rime schemas/Double Pinyin tweaks silently fail to take effect.
- **`IME029`: Niri Wayland compositor support**: Recognizes `niri` in desktop detection and checks `~/.config/niri/config.kdl` for `spawn-at-startup "fcitx5"` (ignoring KDL `//` comments).

## [0.15.0] - 2026-12-30

### Added
- **First-class `rime-frost` (白霜拼音 · `gaboolic/rime-frost`, GPL-3.0) support**:
  - Added `--dict rime-frost` (aliases: `rime-frost`, `rime_frost`, `frost`, `baishuang`, `白霜`) across `imedoc setup`, interactive wizard `imedoc setup -i`, local Web UI `imedoc ui`, and presets (`fcitx5-frost`, `ibus-frost`).
  - Upstream-verified schema mapping from `gaboolic/rime-frost/default.yaml`: Full Pinyin (`rime_frost`), Double Pinyin (`flypy`, `zrm`, `mspy`, `sogou`, `abc`, `ziguang`), Wubi86 (`wubi86`), and Moqi (`moqi`) in both `setup` and `tune --schema`.
  - Updated `probe.py` & `doctor.py` (`IME009`/`IME010`) to detect installed `rime-frost` dictionaries and Lua dependencies cleanly without false warnings.

## [0.14.0] - 2026-12-30

### Added
- **GNOME + Fcitx5 candidate-box positioning diagnostics & auto-fixes (`IME005` / `IME006` / `IME025`–`IME027`)**:
  - `IME025` (`auto_fixable`): Detects when Fcitx5's `kimpanel` DBus addon is disabled under `[Behavior/DisabledAddons]` in `~/.config/fcitx5/config` on GNOME, and losslessly re-enables it during `imedoc fix` (re-indexing remaining disabled addons with SHA-256 backup).
  - `IME026`: Detects conflicting `~/.config/*-flags.conf` (`chrome-flags.conf`, `code-flags.conf`, `electron-flags.conf`, etc.) forcing `--ozone-platform=wayland` / `--ozone-platform-hint=auto` / `--enable-wayland-ime` on GNOME Wayland + Fcitx5 (where Mutter lacks `zwp_input_method_v2`, causing candidate boxes to drift to corners).
  - `IME027` (`auto_fixable`): Detects `PerScreenDPI=False` in `~/.config/fcitx5/conf/classicui.conf` (causes HiDPI/fractional-scaling candidate box drift) and auto-patches `PerScreenDPI=True` losslessly during `imedoc fix`.
  - Enhanced `IME005` (gives direct `gnome-extensions enable kimpanel@kde.org` command when installed but disabled) and `IME006` (flags missing `GTK_IM_MODULE=fcitx` on GNOME Wayland + Fcitx5 that causes XIM fallback & corner-stuck candidate boxes).

## [0.13.1] - 2026-12-29

### Fixed
- **Trailing `--lang zh|en` support on all subcommands**: `imedoc setup ... --lang zh`, `fix`, `tune`, `restore`, `presets`, and `apps` now accept `--lang` after the subcommand (matching `doctor` and `ui`).

## [0.13.0] - 2026-12-29

### Added
- **Composable IME stack setup (`--framework` + `--engine` + `--dict` + `--schema` & `-i`/`--interactive` wizard)** (closes #1):
  - Freely combine framework (`fcitx5` / `ibus`), engine (`rime` / `pinyin` / `mozc` / `hangul`), Rime dictionary (`rime-ice` 雾凇 / `wanxiang` 万象), and Full/Double Pinyin layout (`full`, `flypy`/`xiaohe`, `zrm`, `mspy`, `sogou`, `abc`, `jiajia`, `ziguang`, `gbpy`, `wxsp`), e.g. `imedoc setup --framework fcitx5 --engine rime --dict wanxiang --schema flypy`.
  - Added `ibus-wanxiang` and `ibus-pinyin` presets alongside `fcitx5-wanxiang`.
  - Upstream-verified **Wanxiang (`amzxyz/rime_wanxiang`) `wanxiang.custom.yaml`** generator & lossless patcher (`speller/algebra/__patch: [wanxiang_algebra:/base/小鹤双拼, wanxiang_algebra:/26jian]`) in both `imedoc setup` and `imedoc tune --schema`.
- **Zero-dependency local Web UI (`imedoc ui`)** (closes #1):
  - Pure Python stdlib loopback server (`127.0.0.1`, ephemeral port, strict CSP, per-session CSRF token, zero external requests) providing interactive tabs for **Diagnostics (Doctor)**, **Composable Setup Builder**, **Fix & Tune with live unified diff**, and **SHA-256 Backup Restore**.

## [0.12.0] - 2026-12-28

### Added
- **Rime `*.custom.yaml` silent-failure detector (`IME023`)**: Scans user Rime `*.custom.yaml` files for leading TAB (`\t`) indentation and missing top-level `patch:` keys (the #1 cause of Rime silently ignoring schema/candidate customizations).
- **Invalid `SDL_IM_MODULE=fcitx5` detector (`IME024`)**: Flags `SDL_IM_MODULE=fcitx5` in env/login configs (SDL2/SDL3 games & apps require `SDL_IM_MODULE=fcitx`, even on Fcitx 5).

## [0.11.0] - 2026-12-28

### Added
- **KDE Plasma 6 Wayland legacy `GTK_IM_MODULE`/`QT_IM_MODULE=fcitx` check (`IME022`)**: Detects when KWin Virtual Keyboard is already set to Fcitx 5 on KDE Wayland yet global `GTK_IM_MODULE=fcitx` or `QT_IM_MODULE=fcitx` still lingers (explaining Fcitx5's Wayland deprecation popup banner and guiding users toward clean `XMODIFIERS=@im=fcitx` + `QT_IM_MODULES="wayland;fcitx;ibus"`).

## [0.10.0] - 2026-12-28

### Added
- **KDE Plasma (`~/.config/plasma-workspace/env/*.sh`) & UWSM (`~/.config/uwsm/env*`) env scanning**: Detects invalid `fcitx5` tokens, `GLFW_IM_MODULE=fcitx`, and cross-file conflicts hidden inside KDE Plasma login scripts and Arch/CachyOS/Hyprland UWSM session configs.
- **Self-contained offline HTML diagnostic report (`imedoc doctor --html report.html`)**: Zero-dependency, strict-CSP, XSS-safe dark/light HTML5 report matching the full Linux Day-1 toolkit.

## [0.9.0] - 2026-12-28

### Added
- **Expanded CJK-sensitive desktop app registry (28 → 34 apps)**:
  - Added **Ghostty** and **Alacritty** (`native` category — injects clean `XMODIFIERS`/`GTK_IM_MODULE` and strips erroneous Chromium `--ozone-*` flags), **Vivaldi Browser** (`chromium`), **Element Desktop** and **Anytype** (`electron`), and **Tencent Meeting** (`qt`, `wemeetapp.desktop`).
- **Immutable Fedora Atomic / Bazzite (`rpm-ostree`) awareness**:
  - Detects `/run/ostree-booted`, `bazzite`/`aurora`/`bluefin`, and Fedora `VARIANT_ID=silverblue|kinoite|sericea|sway-atomic`, emitting accurate `rpm-ostree install` / `rpm-ostree uninstall` commands instead of `sudo dnf` across `IME001`, `IME008`, `IME010`, and `IME011`.
- **Kitty / GLFW `GLFW_IM_MODULE` trap check (`IME021`)**:
  - Warns when `GLFW_IM_MODULE` is set to `fcitx` or `fcitx5` (Kitty/GLFW only speaks the IBus DBus protocol provided by Fcitx5 and requires `GLFW_IM_MODULE=ibus`).

## [0.8.0] - 2026-12-27

### Added
- **Expanded CJK-sensitive app compatibility registry (21 → 28 desktop apps)**:
  - Added Electron/Wayland & XWayland compatibility rules for **Kiro IDE**, **Trae IDE**, **Cherry Studio**, **Logseq**, **Joplin**, and **Signal Desktop** (`--ozone-platform-hint=auto --enable-wayland-ime --wayland-text-input-version=3` on KDE/Hyprland/Sway Wayland, XWayland + explicit IM env on GNOME Wayland + Fcitx5).
  - Added bundled-Qt compatibility rule for **Anki** (`anki.desktop` / `net.ankiweb.Anki.desktop`, injecting `QT_IM_MODULE=fcitx` / `XMODIFIERS=@im=fcitx` so flashcards accept CJK input reliably).

## [0.7.0] - 2026-12-27

### Added
- **KDE Plasma 5/6 Wayland Virtual Keyboard diagnostics (`IME020`)**:
  - Reads `~/.config/kwinrc` (`[Wayland] InputMethod[$e]`) on KDE Wayland sessions and warns when `Fcitx 5` is not selected in System Settings -> Keyboard -> Virtual Keyboard (the #1 cause of broken native Wayland IME on Arch/CachyOS/Fedora/openSUSE KDE Plasma 6).
  - Suppresses redundant XDG `~/.config/autostart/fcitx5.desktop` warnings (`IME007`) when KWin already launches Fcitx5 natively.
- **Hyprland Wayland `exec-once` autostart detection (`IME007`)**:
  - Inspects `~/.config/hypr/hyprland.conf` for `exec-once = fcitx5` instead of suggesting XDG `~/.config/autostart/` (which Hyprland ignores by default).

## [0.6.0] - 2026-12-27

### Added
- **Modern plural IM variable & Flatpak override diagnostics (`IME006`)**:
  - Scans `QT_IM_MODULES` / `GTK_IM_MODULES` across shell profiles, `environment.d`, and `~/.local/share/flatpak/overrides/*` (`[Environment]`).
  - Catches and auto-sanitizes invalid `fcitx5` tokens inside plural fallback lists (`QT_IM_MODULES="wayland;fcitx5"` -> `wayland;fcitx`) and Flatpak overrides.
  - Warns when users mistakenly set plural `GTK_IM_MODULES` (silently ignored by GTK 3/4, which only reads singular `GTK_IM_MODULE`) or use `:` / `,` instead of `;` in Qt 6.7+'s `QT_IM_MODULES`.
- **Bottles / Wine container CJK IME passthrough diagnostics (`IME019`)**:
  - Zero-dependency scanner for Flatpak (`~/.var/app/com.usebottles.bottles/data/bottles/bottles/*/bottle.yml`) and native (`~/.local/share/bottles/bottles/*/bottle.yml`) Bottles prefixes.
  - Detects invalid `fcitx5` tokens inside Bottle environment variables and warns when Bottles lack `XMODIFIERS=@im=fcitx` (or `@im=ibus`) passthrough, giving exact `flatpak override --user` fixes.

### Fixed
- **openSUSE `SystemProbe.collect()` direct `zypper`/`rpm` routing**: Resolved an edge case where openSUSE systems could still probe `dpkg-query`/`im-config` before falling back to `rpm`, and enabled direct `librime-lua`/`librime-octagram` detection on openSUSE.

## [0.5.0] - 2026-12-27

### Added
- **Native openSUSE Tumbleweed / Leap / Slowroll (`zypper` / `rpm`) support**, completing full coverage across all four major Linux desktop families (**Debian/Ubuntu `apt`**, **Arch/CachyOS `pacman`**, **Fedora/RHEL `dnf`**, and **openSUSE `zypper`**):
  - Detects `opensuse*` / `sles` / `suse` distributions, queries installed packages via `rpm -qa`, and maps all 6 CJK presets to official openSUSE packages (`fcitx5`, `fcitx5-configtool`, `fcitx5-gtk`, `fcitx5-qt`, `fcitx5-rime`, `librime-lua`, `google-noto-sans-cjk-fonts`, etc.) using `sudo zypper install -y`.
  - Tailors `IME001`, `IME008`, `IME010`, and `IME011` install/removal hints directly to `zypper`.
- **`imedoc doctor --markdown` (`--md`)**: Emits a clean GitHub-Flavored Markdown table ready to paste into GitHub Issues or Linux community troubleshooting posts.

## [0.4.0] - 2026-12-27

### Added
- **Native Fedora Workstation & RPM-family (`dnf` / `rpm`) support**, completing full coverage across the three major Linux desktop families (**Debian/Ubuntu `apt`**, **Arch/CachyOS `pacman`**, and **Fedora/RHEL/Nobara/Bazzite `dnf`**):
  - Detects RPM-family distributions (`ID=fedora`, `rhel`, `centos`, `rocky`, `almalinux`, `nobara`, `bazzite`, `ultramarine`, or `ID_LIKE=fedora|rhel`) and queries installed packages via `rpm -qa`.
  - Maps all 6 CJK presets to official Fedora RPM packages (`fcitx5`, `fcitx5-configtool`, `fcitx5-gtk`, `fcitx5-qt`, `fcitx5-rime`, `fcitx5-autostart`, `librime-lua`, `google-noto-sans-cjk-fonts`, etc.) using `sudo dnf install -y` while skipping Debian-only `im-config`.
  - Recognizes Fedora's `/usr/lib64/rime-plugins/librime-lua.so`, split `fcitx5-gtk3`/`fcitx5-gtk4` & `fcitx5-qt5`/`fcitx5-qt6` frontends, and both static & variable CJK font packages (`google-noto-sans-cjk-fonts` / `google-noto-sans-cjk-vf-fonts`) with zero false positives.

## [0.3.0] - 2026-12-26

### Added
- **Native CachyOS & Arch Linux (`pacman`) support across `doctor`, `setup`, `fix`, `tune`, and `restore`** *(thanks to community feedback from `@勤劳的豹子` on Zhihu)*:
  - Detects Arch-family distributions (`ID=cachyos`, `arch`, `endeavouros`, `manjaro`, `garuda`, `artix`, or `ID_LIKE=arch`) and queries installed packages via `pacman -Q`.
  - Maps all 6 CJK presets (`fcitx5-rime`, `fcitx5-wanxiang`, `fcitx5-pinyin`, `gnome-ibus-rime`, `ja-mozc`, `ko-hangul`) to official Arch/CachyOS `[extra]` packages (`fcitx5`, `fcitx5-configtool`, `fcitx5-gtk`, `fcitx5-qt`, `fcitx5-rime`, `librime`, `noto-fonts-cjk`, etc.) using safe, idempotent `sudo pacman -S --needed --noconfirm` (never runs partial-upgrade `-Sy`, and skips Debian-only `im-config`).
  - Recognizes Arch's bundled `/usr/lib/rime-plugins/librime-lua.so` & `librime-octagram.so` inside `librime`, `fcitx5-gtk`/`fcitx5-qt` frontends, and `noto-fonts-cjk` / `adobe-source-han-sans-cn-fonts` / `wqy-microhei` without false-positive Debian package warnings.

## [0.2.2] - 2026-12-25

### Added
- **Official PyPI publication (`uvx imedoc` / `pipx install imedoc`)**: Published via GitHub Actions OIDC Trusted Publishing with PyPI-ready absolute documentation asset URLs.

## [0.2.1] - 2026-12-25

### Fixed & Optimized
- **Zed Editor (`dev.zed.Zed.desktop`) native Wayland fix**: Reclassified Zed from `electron` to `native` (Rust/GPUI `winit`), injecting standard IME environment variables and stripping any erroneous Chromium `--ozone-*` flags so Zed launches cleanly on Wayland.
- **Lossless incremental `default.custom.yaml` merging in `imedoc tune`**: Running `imedoc tune --page-size 7` after pinning Double Pinyin (`--schema flypy`) now preserves your existing schema and custom YAML entries (`ascii_composer`, hotkeys, etc.), and vice versa.
- **Full `imedoc tune` support on Ubuntu GNOME Wayland (`gnome-ibus-rime`)**: Added `ibus_rime.custom.yaml` candidate orientation (`--layout horizontal|vertical`), IBus panel custom font (`--font`), and GNOME `switch-input-source` keybinding (`--hotkey`) support for IBus stacks.
- **Complete runtime rollback (`imedoc restore`)**: Snapshots GNOME/IBus `gsettings` values before mutation, consolidates `imedoc setup` backups into a single atomic snapshot, and automatically triggers `rime_deployer --build`, `fcitx5-remote -r`, and `update-desktop-database` on restore so Rime's compiled `build/` cache immediately reflects rollbacks.
- **Flatpak `--env=` sandbox penetration & FreeDesktop `Exec=` escaping**: Automatically rewrites `flatpak run` entries to pass `--env=XMODIFIERS=... --env=QT_IM_MODULE=...` inside the Flatpak container, and strictly escapes `$` and `` ` `` inside double-quoted `Exec=` arguments idempotently.
- **Preserves non-US XKB keyboard layouts & domain mirrors**: Retains non-US keyboard layouts (e.g., `gb`, `de`, `jp`, `us-dvorak`) when generating `~/.config/fcitx5/profile`, and supports domain-replacement GitHub mirrors (`https://kkgithub.com`) alongside URL-prefix proxies (`https://ghfast.top`).
- **Expanded app registry (21 app families) & CI `ruff` linting**: Added Google Antigravity, Microsoft Edge, Brave, Slack, Sublime Text, and Flathub desktop IDs for VS Code (`com.visualstudio.code.desktop`) and WPS Office (`com.wps.Office.desktop`), plus `ruff check` in CI and optional OIDC PyPI publishing in `release.yml`.

## [0.2.0] - 2026-12-25

### Added
- **True zero-click GNOME `gsettings` integration (`IME017`, `IME018`, `setup` & `fix`)**:
  - `gnome-ibus-rime` now automatically registers `('ibus', 'rime')` in `org.gnome.desktop.input-sources` and disables IBus switcher popup delay (`switcher-delay-time -1`).
  - Switching to Fcitx5 automatically detects and cleans stale `('ibus', ...)` entries in GNOME input sources while preserving your XKB keyboard layouts.
- **Candidate UI, HiDPI & Hotkey tuner (`imedoc tune`)**:
  - Tune Fcitx5 candidate list (`--layout horizontal|vertical`), HiDPI scaling (`--hidpi`), font (`--font "Noto Sans CJK SC 13"`), theme (`--theme`), Rime page size (`--page-size 7`), schema (`--schema`), and toggle hotkey (`--hotkey super+space` to avoid IDE `Ctrl+Space` conflicts), all with `--dry-run`, backup snapshots, and live reload.
- **Double Pinyin `--schema` & Wanxiang open grammar model `--with-grammar`**:
  - `imedoc setup --schema full|flypy|mspy|zrm|sogou|abc|jiajia|ziguang` pins your preferred Pinyin/Double Pinyin schema cleanly.
  - `imedoc setup --with-grammar` installs `librime-plugin-octagram`, downloads the open-source Wanxiang LTS grammar model (`CC-BY-4.0`, supports `--mirror`), applies the official `rime-ice` octagram patch, and pre-compiles automatically.
- **Lifecycle maintenance commands**: `imedoc update` (safely updates upstream Rime dictionary while protecting user custom files + auto-rebuilds), `imedoc self-update`, and `imedoc uninstall`.
- **Expanded desktop app registry**: Added QQ Linux, Feishu (Lark), DingTalk, Typora, Telegram Desktop, and Zed Editor alongside VS Code, Cursor, Windsurf, Chrome, Chromium, Obsidian, Discord, WeChat Linux, WPS Office, and JetBrains IDEs.
- **Automated release workflow**: Added `.github/workflows/release.yml` to build and upload `.deb`, `.pyz`, and `SHA256SUMS.txt` automatically on version tags.

### Changed
- **Refined `IME005` (Kimpanel)**: Only warns on GNOME **Wayland** sessions (no false alarm on GNOME X11 where Fcitx5 ClassicUI already works natively).

## [0.1.2] - 2026-12-25

### Added
- **Smooth Windows/macOS-style Fcitx5 behavior (`IME016` + `imedoc fix`)**: Automatically configures `ActiveByDefault=True` and `ShareInputState=All` under `[Behavior]` in `~/.config/fcitx5/config` (losslessly preserving existing hotkeys/sections) so switching between WeChat/Chrome/VS Code or reopening apps no longer bounces back to English keyboard. Opt out anytime with `--no-behavior`.
- **Clean Full-Pinyin default for `rime-ice`**: `imedoc setup` writes a clean `default.custom.yaml` pinning Full Pinyin (`rime_ice`) by default so new users never accidentally land on Double Pinyin or T9 (pass `--all-schemas` to keep all Double Pinyin schemas).
- **Live Fcitx5 hot reload**: Automatically triggers `fcitx5-remote -r` when Fcitx5 profile/config changes are applied so behavior updates take effect immediately.

## [0.1.1] - 2026-12-25

### Fixed
- **Critical `im-config -m` parsing fix**: Read `IM_CONFIG_ACTIVE` / `IM_CONFIG_AUTOMATIC` (lines 2–3) instead of `IM_CONFIG_AUTOBASE` (line 5, which is always `ibus` on Ubuntu GNOME). Fixes the real-world bug where running `imedoc fix` immediately after `imedoc setup` (before logout) misidentified the target framework as `ibus`.
- **`IME014` false positive fix**: Only warn on `~/.pam_environment` when it actually contains IME environment variables, ignoring Ubuntu's default locale-only `LANG`/`LC_*` file.

### Added
- **True zero-click out-of-the-box `imedoc setup`**:
  - Automatically pre-configures `~/.config/fcitx5/profile` with `keyboard-us` + the preset's CJK engine (`rime`/`pinyin`/`mozc`/`hangul`), eliminating manual `fcitx5-configtool` setup.
  - Automatically pre-compiles Rime schemas & dictionaries via `rime_deployer --build`, eliminating manual tray "Deploy".
  - Automatically purges residual `rc` legacy `fcitx4` config packages and runs matching user-local `fix` overrides right at the end of `setup` (disable with `--no-fix`).
- **`IME015` diagnostic rule**: Detects when `~/.config/fcitx5/profile` has no CJK engine enabled and auto-fixes it via `imedoc fix`.

## [0.1.0] - 2026-12-25

### Added
- **Environment-aware diagnostics (`imedoc doctor [--json]`)**: 14 structured rules (`IME001`–`IME014`) detecting legacy `fcitx4`/`sogoupinyin` conflicts, dual-daemon clashes, `im-config` mismatches, GNOME Wayland `input-method-v2` trade-offs, Kimpanel status, invalid `fcitx5` env tokens, missing Fcitx5 frontends/autostart, missing `librime-plugin-lua`/`librime-plugin-octagram`, CJK fonts, and CJK-sensitive desktop apps.
- **Smart one-stop setup (`imedoc setup`)**: Declarative Ubuntu/Debian presets (`gnome-ibus-rime`, `fcitx5-rime`, `fcitx5-wanxiang`, `fcitx5-pinyin`, `ja-mozc`, `ko-hangul`) with desktop/session-aware recommendations, upstream license disclosures, `--mirror` support, and `--dry-run`.
- **Safe auto-fix & lossless rollback (`imedoc fix`, `imedoc restore`)**: Idempotent user-local `.desktop` patching for VS Code, Cursor, Windsurf, Chrome, Chromium, Obsidian, Discord, WeChat Linux, WPS Office, and JetBrains IDEs, plus `environment.d` and Fcitx5 autostart management with unified diff `--dry-run`, SHA-256 verified backup snapshots, and one-command restore.
- **Zero-dependency distribution**: Pure Python 3.10+ standard library with standalone zipapp (`imedoc.pyz`), Debian/Ubuntu `.deb` builder, and `install.sh`.
- **Bilingual CLI & docs**: Automatic locale detection with `--lang en|zh` and full `README.md` + `README_ZH.md`.
