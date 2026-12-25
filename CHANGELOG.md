# Changelog

All notable changes to `imedoc` will be documented in this file.

## [0.1.0] - 2026-12-25

### Added
- **Environment-aware diagnostics (`imedoc doctor [--json]`)**: 14 structured rules (`IME001`–`IME014`) detecting legacy `fcitx4`/`sogoupinyin` conflicts, dual-daemon clashes, `im-config` mismatches, GNOME Wayland `input-method-v2` trade-offs, Kimpanel status, invalid `fcitx5` env tokens, missing Fcitx5 frontends/autostart, missing `librime-plugin-lua`/`librime-plugin-octagram`, CJK fonts, and CJK-sensitive desktop apps.
- **Smart one-stop setup (`imedoc setup`)**: Declarative Ubuntu/Debian presets (`gnome-ibus-rime`, `fcitx5-rime`, `fcitx5-wanxiang`, `fcitx5-pinyin`, `ja-mozc`, `ko-hangul`) with desktop/session-aware recommendations, upstream license disclosures, `--mirror` support, and `--dry-run`.
- **Safe auto-fix & lossless rollback (`imedoc fix`, `imedoc restore`)**: Idempotent user-local `.desktop` patching for VS Code, Cursor, Windsurf, Chrome, Chromium, Obsidian, Discord, WeChat Linux, WPS Office, and JetBrains IDEs, plus `environment.d` and Fcitx5 autostart management with unified diff `--dry-run`, SHA-256 verified backup snapshots, and one-command restore.
- **Zero-dependency distribution**: Pure Python 3.10+ standard library with standalone zipapp (`imedoc.pyz`), Debian/Ubuntu `.deb` builder, and `install.sh`.
- **Bilingual CLI & docs**: Automatic locale detection with `--lang en|zh` and full `README.md` + `README_ZH.md`.
