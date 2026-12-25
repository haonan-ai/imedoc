# Contributing to imedoc

Thank you for helping make CJK input on Linux/Ubuntu painless!

## Design Principles
1. **Zero external runtime dependencies**: Keep `src/imedoc/` strictly Python 3.10+ standard library so `imedoc` runs on every Ubuntu/Debian system without PEP 668 `pip` friction.
2. **Safe & reversible by default**: Never silently overwrite system `/usr/share/applications/` or `/etc/` files without explicit consent; always prefer user-local overrides (`~/.local/share/applications/`, `~/.config/environment.d/`) with atomic backup snapshots and `--dry-run` previews.
3. **Clean licensing**: `imedoc` is MIT-licensed. Never commit third-party GPL dictionaries, proprietary binaries, or commercial input method models into this repository.

## Local Development & Testing

```bash
git clone https://github.com/haonan-ai/imedoc.git
cd imedoc

# Run full unit & E2E test suite
PYTHONPATH=src python3 -m unittest discover -s tests -v

# Run CLI locally without touching your real HOME
PYTHONPATH=src python3 -m imedoc --home /tmp/imedoc-sandbox doctor

# Build standalone zipapp and .deb package
python3 scripts/build_zipapp.py
python3 scripts/build_deb.py
```

## Adding a New App Compatibility Rule
1. Add the app's `.desktop` pattern in `src/imedoc/apps.py` (`APP_RULES`).
2. Add or extend unit tests in `tests/test_desktop.py` and `tests/test_fixer_and_restore.py` verifying strict idempotency and exact rollback.
3. Ensure `python3 -m unittest discover -s tests -v` passes cleanly.
