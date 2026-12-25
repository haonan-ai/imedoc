# Changelog

All notable changes to `imedoc` will be documented in this file.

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
