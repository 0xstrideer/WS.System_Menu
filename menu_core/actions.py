"""Resolve e executa as ações dos itens folha.

* ``action = "modulo:funcao"``: carrega ``<modules_dir>/modulo.py`` e chama
  ``funcao(ctx)``.
* ``command = "ping -c 1 {host}"``: pede os placeholders ao usuário e roda o
  comando **sem shell**. A substituição acontece depois da divisão em
  argumentos, então um valor com espaços ou ``; rm -rf`` vira um único
  argumento literal, nunca código de shell.
"""

from __future__ import annotations

import importlib.util
import shlex
import shutil
import string
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .platform import IS_WINDOWS


class ActionError(Exception):
    """Erro de configuração/resolução de uma ação (mensagem já amigável)."""


# ---------------------------------------------------------------- funções Python

_module_cache: dict[Path, object] = {}


def load_module(modules_dir: Path, module_name: str):
    """Importa ``<modules_dir>/<module_name>.py`` (com cache).

    Usamos ``spec_from_file_location`` em vez de mexer no ``sys.path`` para
    que um módulo chamado, por exemplo, ``json.py`` não sombreie a
    biblioteca padrão (nem seja sombreado por ela).
    """
    path = (modules_dir / f"{module_name}.py").resolve()
    if not path.is_file():
        raise ActionError(f"módulo '{module_name}' não encontrado em {modules_dir}")

    module = _module_cache.get(path)
    if module is None:
        import_spec = importlib.util.spec_from_file_location(f"menu_modules.{module_name}", path)
        module = importlib.util.module_from_spec(import_spec)
        # Registrar antes de executar: dataclasses/pickle consultam sys.modules.
        sys.modules[import_spec.name] = module
        try:
            import_spec.loader.exec_module(module)
        except Exception as exc:
            sys.modules.pop(import_spec.name, None)
            raise ActionError(f"erro ao importar '{module_name}': {type(exc).__name__}: {exc}") from exc
        _module_cache[path] = module
    return module


def load_function(modules_dir: Path, spec: str) -> Callable:
    """Resolve ``modulo:funcao`` para a função chamável."""
    module_name, _, func_name = spec.partition(":")
    func = getattr(load_module(modules_dir, module_name), func_name, None)
    if not callable(func):
        raise ActionError(f"função '{func_name}' não existe em '{module_name}'")
    return func


# ---------------------------------------------------------------- comandos externos

def split_command(command: str | list[str]) -> list[str]:
    """Divide o comando em argumentos.

    No Windows usamos ``posix=False`` para não comer as barras invertidas de
    caminhos como ``C:\\tools\\x.exe``; as aspas externas são removidas à mão.
    Para evitar qualquer ambiguidade, a configuração aceita uma lista.
    """
    if isinstance(command, list):
        return list(command)
    if not IS_WINDOWS:
        return shlex.split(command)
    parts = shlex.split(command, posix=False)
    return [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]


def placeholders(command: str | list[str]) -> list[str]:
    """Nomes dos ``{placeholders}`` na ordem em que aparecem, sem repetição."""
    names: list[str] = []
    for part in command if isinstance(command, list) else [command]:
        for _, name, _, _ in string.Formatter().parse(part):
            if name and name not in names:
                names.append(name)
    return names


def build_argv(command: str | list[str], values: dict[str, str]) -> list[str]:
    return [arg.format_map(values) for arg in split_command(command)]


def run_command(argv: list[str]) -> int:
    """Executa sem shell e devolve o código de saída."""
    if not argv:
        raise ActionError("comando vazio")
    exe = shutil.which(argv[0])
    if exe is None:
        hint = " (comandos internos do CMD, como 'dir', precisam de ['cmd', '/c', 'dir'])" if IS_WINDOWS else ""
        raise ActionError(f"programa '{argv[0]}' não encontrado no PATH{hint}")
    sys.stdout.flush()
    return subprocess.run([exe, *argv[1:]], check=False).returncode


# ---------------------------------------------------------------- contexto

@dataclass
class ActionContext:
    """O que uma função de módulo recebe. Tudo opcional de usar."""

    config: object
    item: object
    msg: object                       # Messages: success/error/warning/info
    ask: Callable[[str], str]
    confirm: Callable[..., bool]
    pause: Callable[..., None]
    os_name: str
    state: dict = field(default_factory=dict)  # compartilhado entre ações na sessão

    def run(self, argv: list[str]) -> int:
        """Atalho para módulos rodarem comandos externos com a mesma política."""
        return run_command(argv)

    def module(self, name: str):
        """Outro módulo do mesmo ``modules_dir`` (ex.: ``ctx.module("settings")``)."""
        return load_module(self.config.modules_dir, name)


def execute(item, ctx: ActionContext) -> None:
    """Executa um item folha. Erros sobem para o laço, que os mostra."""
    if item.kind == "action":
        func = load_function(ctx.config.modules_dir, item.action)
        func(ctx)
    elif item.kind == "command":
        values = {}
        for name in placeholders(item.command):
            question = item.prompts.get(name, f"{name}")
            values[name] = ctx.ask(f" {question}: ")
            if not values[name]:
                raise ActionError(f"valor vazio para '{name}', comando cancelado")
        argv = build_argv(item.command, values)
        ctx.msg.info("$ " + " ".join(shlex.quote(a) for a in argv))
        code = run_command(argv)
        if code == 0:
            ctx.msg.success("comando concluído")
        else:
            ctx.msg.warning(f"comando terminou com código {code}")
    else:
        raise ActionError(f"item '{item.title}' não é executável")
