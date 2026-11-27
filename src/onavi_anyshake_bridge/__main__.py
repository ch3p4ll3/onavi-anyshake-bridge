"""Allow ``python -m onavi_anyshake_bridge``."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
