"""menu_core: framework de menus de terminal no estilo Chan-vy v1.x.

Uso::

    import menu_core
    raise SystemExit(menu_core.run("config/menu.toml"))
"""

from __future__ import annotations

import sys
from pathlib import Path

from . import platform
from .config import Config, ConfigError, load
from .menu import MenuApp

__all__ = ["run", "load", "MenuApp", "Config", "ConfigError"]
__version__ = "1.0.0"

MIN_PYTHON = (3, 10)  # 3.10 só com JSON; TOML exige 3.11 (tomllib)


def run(config_path: str | Path) -> int:
    """Carrega a configuração, prepara o terminal e roda o menu.

    Devolve o código de saída (0 normal, 1 config inválida, 130 Ctrl+C,
    143 SIGTERM) para o chamador passar a ``sys.exit``.
    """
    if sys.version_info < MIN_PYTHON:
        print(f"menu_core requer Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+", file=sys.stderr)
        return 1

    platform.setup_utf8()
    vt_ok = platform.enable_windows_vt()
    platform.install_signal_handlers()

    try:
        config = load(config_path)
    except ConfigError as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1

    # Console do Windows sem VT: ANSI apareceria como lixo, então sem cores.
    colors = None if vt_ok else False
    return MenuApp(config, colors=colors).run()
