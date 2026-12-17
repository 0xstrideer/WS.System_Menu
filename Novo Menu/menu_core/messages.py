"""Mensagens padronizadas de sucesso, erro, aviso e informação."""

from __future__ import annotations

import sys

from .colors import Palette


class Messages:
    """Prefixos no estilo do Chan-vy (``[!]``, ``[+]``...) com cor por tipo.

    Usa as cores nomeadas diretamente (verde/vermelho/amarelo) porque o
    significado de sucesso/erro não deve mudar com o tema.
    """

    def __init__(self, enabled_colors: bool = True, stream=None, info_color: str = "cyan"):
        self._p = Palette(
            {"primary": "green", "secondary": "red", "accent": "yellow", "text": info_color},
            enabled=enabled_colors,
        )
        self._stream = stream

    def _out(self, role: str, prefix: str, text: str) -> None:
        stream = self._stream or sys.stdout
        print(self._p(role, f" {prefix} {text}"), file=stream, flush=True)

    def success(self, text: str) -> None:
        self._out("primary", "[+]", text)

    def error(self, text: str) -> None:
        self._out("secondary", "[x]", text)

    def warning(self, text: str) -> None:
        self._out("accent", "[!]", text)

    def info(self, text: str) -> None:
        self._out("text", "[*]", text)
