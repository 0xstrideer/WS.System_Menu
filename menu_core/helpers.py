"""Utilidades pequenas de texto e entrada."""

from __future__ import annotations

import re
import shutil
import unicodedata

_ANSI_RE = re.compile(r"\033\[[0-9;]*[A-Za-z]")


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def visible_len(text: str) -> int:
    """Largura visível (ignora sequências ANSI)."""
    return len(strip_ansi(text))


def display_width(text: str) -> int:
    """Colunas ocupadas no terminal: ignora ANSI e acentos combinantes;
    caracteres largos do Leste Asiático (como ㉿) ocupam 2."""
    width = 0
    for ch in strip_ansi(text):
        if unicodedata.combining(ch):
            continue
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def terminal_width(default: int = 80) -> int:
    return shutil.get_terminal_size((default, 24)).columns


def truncate(text: str, width: int, ellipsis: str = "...") -> str:
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width <= len(ellipsis):
        return text[:width]
    return text[: width - len(ellipsis)] + ellipsis


def center(text: str, width: int) -> str:
    """Centraliza como o Chan-vy: sobra extra vai para a direita."""
    if len(text) >= width:
        return text
    left = (width - len(text)) // 2
    return " " * left + text + " " * (width - len(text) - left)


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "item"


def clean_input(text: str) -> str:
    """Remove espaços e o BOM (U+FEFF).

    O pipe do Windows PowerShell 5.1 (``"x" | launch.cmd``) prefixa o stdin
    com BOM, e ``str.strip()`` não o considera espaço.
    """
    return text.replace("\ufeff", "").strip()


def ask(prompt: str = "") -> str:
    """input() limpo. EOFError e KeyboardInterrupt sobem para o chamador."""
    return clean_input(input(prompt))


def confirm(question: str, default: bool = False, ask_fn=None) -> bool:
    """Pergunta sim/não. ``ask_fn`` permite injetar a entrada (testes)."""
    hint = "[S/n]" if default else "[s/N]"
    answer = (ask_fn or ask)(f" {question} {hint} ").strip().lower()
    if not answer:
        return default
    return answer in {"s", "sim", "y", "yes"}


def pause(message: str = "Pressione Enter para continuar...") -> None:
    try:
        input(message)
    except EOFError:
        pass
