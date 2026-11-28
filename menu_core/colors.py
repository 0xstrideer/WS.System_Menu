"""Tabela ANSI e paleta nomeada.

O Chan-vy usa apenas cores "bold" (``\\e[1;3Xm``); seguimos o mesmo padrão:
cada nome de cor vira o código negrito correspondente.
"""

from __future__ import annotations

import os

RESET = "\033[0m"

# Nome -> parâmetros SGR. Todas em negrito, como no original.
NAMED: dict[str, str] = {
    "black": "1;30",
    "red": "1;31",
    "green": "1;32",
    "yellow": "1;33",
    "blue": "1;34",
    "magenta": "1;35",
    "cyan": "1;36",
    "white": "1;37",
    "gray": "90",       # cinza (preto brilhante), sem negrito: textos secundários
}

# Papéis usados pelo renderer e suas cores padrão (tema Chan-vy).
DEFAULT_ROLES: dict[str, str] = {
    "primary": "red",      # slugs, índices, nome do app, banner
    "secondary": "yellow", # [[ ]], separadores ||, versão, "Home"
    "accent": "green",     # moldura do prompt ┌─[ ]─ └──►
    "text": "white",       # rótulos das entradas
    "muted": "gray",       # tema panel: bordas, rótulos de grupo, sombra do banner
    "art": "white",        # tema panel: banner e logo
    "info": "cyan",        # mensagens [*] (ajuda, "Até mais!")
}


def color_disabled_by_env() -> bool:
    """NO_COLOR (https://no-color.org): qualquer valor não vazio desativa cores."""
    return bool(os.environ.get("NO_COLOR"))


class Palette:
    """Aplica cores por papel. Com ``enabled=False`` devolve o texto puro."""

    def __init__(self, roles: dict[str, str] | None = None, enabled: bool = True):
        merged = dict(DEFAULT_ROLES)
        merged.update(roles or {})
        unknown = {v for v in merged.values() if v not in NAMED}
        if unknown:
            raise ValueError(f"cor desconhecida: {', '.join(sorted(unknown))}")
        self.roles = merged
        self.enabled = enabled

    def __call__(self, role: str, text: str) -> str:
        if not self.enabled or not text:
            return text
        return f"\033[{NAMED[self.roles[role]]}m{text}{RESET}"
