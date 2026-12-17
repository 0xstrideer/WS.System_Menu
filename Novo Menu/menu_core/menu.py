"""Laço principal de navegação.

Diferente do Chan-vy (onde cada submenu chamava ``menu`` de novo e a pilha de
chamadas do Bash só crescia), aqui a navegação é um ``while`` sobre uma pilha
explícita de menus: entrar empilha, voltar desempilha, ``/menu`` corta até a
raiz. Uma sessão longa usa memória constante.
"""

from __future__ import annotations

import sys
import traceback
from typing import Callable

from . import actions, helpers, platform
from .colors import Palette, color_disabled_by_env
from .config import Config, Item
from .messages import Messages
from .navigation import interpret
from .renderer import create_renderer

EXIT_OK = 0
EXIT_INTERRUPTED = 130   # convenção de shells para Ctrl+C (128 + SIGINT)
EXIT_TERMINATED = 143    # 128 + SIGTERM


class MenuApp:
    def __init__(
        self,
        config: Config,
        *,
        input_fn: Callable[[str], str] = input,
        width_fn: Callable[[], int] = helpers.terminal_width,
        colors: bool | None = None,
        unicode: bool | None = None,
        clear: bool | None = None,
        out=None,
    ):
        """Os parâmetros opcionais existem para testes: ``None`` = detectar."""
        self.cfg = config
        self.input = input_fn
        self.width = width_fn
        self.out = out
        ap = config.appearance

        if colors is None:
            colors = ap.color and not color_disabled_by_env() and platform.is_tty()
        if unicode is None:
            unicode = platform.supports_unicode(charset=ap.charset)
        if clear is None:
            clear = ap.clear_screen
        self.clear_enabled = clear

        self.palette = Palette(ap.colors, enabled=colors)
        self.renderer = create_renderer(config, self.palette, unicode=unicode)
        self.msg = Messages(enabled_colors=colors, stream=out, info_color=ap.colors["info"])
        self.stack: list[Item] = [config.root]
        self.flash: list[tuple[str, str]] = []  # mensagens para a próxima tela
        self.state: dict = {}

    # ------------------------------------------------------------ saída

    def _print(self, text: str = "") -> None:
        print(text, file=self.out or sys.stdout, flush=True)

    def _ask(self, prompt: str) -> str:
        return helpers.clean_input(self.input(prompt))

    def _draw(self) -> str:
        """Desenha a tela atual e lê uma linha do usuário."""
        width = self.width()
        platform.clear_screen(self.clear_enabled)
        for line in self.renderer.screen(self.stack, width):
            self._print(line)
        if self.flash:
            self._print()
        for kind, text in self.flash:
            getattr(self.msg, kind)(text)
        self.flash.clear()
        self._print()
        line1, line2 = self.renderer.prompt([m.title for m in self.stack], width)
        self._print(line1)
        return self._ask(line2)

    # ------------------------------------------------------------ laço

    def run(self) -> int:
        try:
            return self._loop()
        except KeyboardInterrupt:
            self._print()
            self.msg.warning("interrompido (Ctrl+C)")
            return EXIT_INTERRUPTED
        except EOFError:  # Ctrl+D no Linux/macOS, Ctrl+Z+Enter no Windows
            self._print()
            self.msg.info(self.cfg.texts["goodbye"])
            return EXIT_OK
        except platform.Terminated:
            self._print()
            self.msg.warning("encerrado por sinal")
            return EXIT_TERMINATED

    def _loop(self) -> int:
        while True:
            choice = interpret(self._draw(), self.stack[-1].items)

            if choice.kind == "exit":
                self.msg.info(self.cfg.texts["goodbye"])
                return EXIT_OK
            if choice.kind == "home":
                del self.stack[1:]
            elif choice.kind == "back":
                if len(self.stack) > 1:
                    self.stack.pop()
            elif choice.kind == "help":
                self.flash.append(("info", "Digite o número, /slug ou slug da opção. "
                                           "Comandos: /back, /menu, /exit."))
            elif choice.kind == "invalid":
                self.flash.append(("warning", f"{self.cfg.texts['invalid']} ({choice.raw.strip()})"))
            elif choice.kind == "select":
                if self._select(choice.item):
                    self.msg.info(self.cfg.texts["goodbye"])
                    return EXIT_OK
            # "empty": apenas redesenha

    def _select(self, item: Item) -> bool:
        """Processa um item escolhido. Devolve True se o app deve encerrar."""
        if item.kind == "submenu":
            self.stack.append(item)
        elif item.kind == "back":
            if len(self.stack) > 1:
                self.stack.pop()
        elif item.kind == "exit":
            return True
        else:
            self._run_action(item)
        return False

    def _run_action(self, item: Item) -> None:
        """Executa a ação isolando falhas: nada aqui derruba o menu.

        Só ``platform.Terminated`` (SIGTERM real) escapa, para encerrar.
        """
        self._print()
        ctx = actions.ActionContext(
            config=self.cfg, item=item, msg=self.msg, ask=self._ask,
            confirm=self._confirm, pause=self._pause,
            os_name=platform.os_name(), state=self.state,
        )
        try:
            actions.execute(item, ctx)
        except actions.ActionError as exc:
            self.msg.error(str(exc))
        except KeyboardInterrupt:
            self._print()
            self.msg.warning("ação interrompida (Ctrl+C)")
        except EOFError:
            self._print()
            self.msg.warning("entrada encerrada durante a ação")
            raise  # sem stdin não há como continuar o menu
        except SystemExit as exc:
            self.msg.warning(f"a ação tentou encerrar o programa (código {exc.code}); voltando ao menu")
        except Exception as exc:
            self.msg.error(f"falha em '{item.title}': {type(exc).__name__}: {exc}")
            # Última linha do traceback dentro do módulo ajuda a depurar.
            tb = traceback.extract_tb(exc.__traceback__)
            if tb:
                frame = tb[-1]
                self.msg.info(f"em {frame.filename}:{frame.lineno}")
        if item.pause:
            self._pause()

    def _confirm(self, question: str, default: bool = False) -> bool:
        return helpers.confirm(question, default, ask_fn=self._ask)

    def _pause(self, message: str | None = None) -> None:
        try:
            self.input(message or f" {self.cfg.texts['pause']}")
        except EOFError:
            pass
