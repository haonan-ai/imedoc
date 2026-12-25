"""Allow execution via `python3 -m imedoc`."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
