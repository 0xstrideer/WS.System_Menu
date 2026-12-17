"""Interpreta o que o usuário digitou no prompt.

Como no Chan-vy, a navegação é só por digitação: ``/slug``, ``slug`` ou o
número da opção. Comandos internos também aceitam a barra opcional.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import Item

BACK = {"back", "voltar", ".."}
HOME = {"menu"}
EXIT = {"exit", "sair", "quit"}
HELP = {"help", "ajuda", "?"}


@dataclass
class Choice:
    kind: str            # "select" | "back" | "home" | "exit" | "help" | "empty" | "invalid"
    item: Item | None = None
    raw: str = ""


def interpret(text: str, items: list[Item]) -> Choice:
    raw = text
    text = text.strip()
    if not text:
        return Choice("empty", raw=raw)

    key = text.lower()
    if key.startswith("/"):
        key = key[1:].strip()

    if key in EXIT:
        return Choice("exit", raw=raw)
    if key in HOME:
        return Choice("home", raw=raw)
    if key in BACK:
        return Choice("back", raw=raw)
    if key in HELP:
        return Choice("help", raw=raw)

    if key.isdigit():
        n = int(key)
        if 1 <= n <= len(items):
            return Choice("select", items[n - 1], raw)
        return Choice("invalid", raw=raw)

    for item in items:
        if key == item.slug or key in item.aliases:
            return Choice("select", item, raw)
    return Choice("invalid", raw=raw)
