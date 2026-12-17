"""Utilidades compartilhadas pelos testes."""

from __future__ import annotations

import copy
import io
from pathlib import Path

from menu_core.config import parse
from menu_core.menu import MenuApp

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"

BASE = {
    "app": {"name": "Test", "version": "1.0", "author": "@me", "description": "desc",
            "last_update": "2026-01-01", "modules_dir": "modules"},
    "appearance": {"banner": "  @@@ !!!\n  ::: @@@"},
    "menu": {
        "title": "Home",
        "items": [
            {"title": "Information Gathering", "slug": "info", "aliases": ["ig"], "items": [
                {"title": "Hello", "action": "sample:hello"},
                {"title": "Fails", "action": "sample:fails"},
                {"title": "Deep", "slug": "deep", "items": [
                    {"title": "Leaf", "action": "sample:hello"},
                ]},
            ]},
            {"title": "Echo", "slug": "echo", "command": ["python", "-c", "print('{word}')"]},
            {"title": "Quit", "slug": "quit-now", "action": "exit"},
        ],
    },
}


def raw(**overrides) -> dict:
    data = copy.deepcopy(BASE)
    for section, values in overrides.items():
        data.setdefault(section, {}).update(values)
    return data


def config(data: dict | None = None):
    return parse(data if data is not None else raw(), base_dir=FIXTURES)


class Script:
    """Substitui ``input``: devolve as respostas em ordem e registra os prompts.

    Uma resposta pode ser uma exceção (KeyboardInterrupt, EOFError...), que é
    levantada no lugar de devolver texto. Ao acabar o roteiro, EOFError.
    """

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts: list[str] = []

    def __call__(self, prompt: str = "") -> str:
        self.prompts.append(prompt)
        if not self.answers:
            raise EOFError
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException) or (isinstance(answer, type) and issubclass(answer, BaseException)):
            raise answer
        return answer


def make_app(*answers, cfg=None, width=80, unicode=True, colors=False):
    out = io.StringIO()
    script = Script(*answers)
    app = MenuApp(cfg or config(), input_fn=script, width_fn=lambda: width,
                  colors=colors, unicode=unicode, clear=False, out=out)
    return app, script, out
