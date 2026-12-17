"""``python -m menu_core [config]``. Sem argumento, usa config/menu.toml."""

import sys

from . import run

if __name__ == "__main__":
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else "config/menu.toml"))
