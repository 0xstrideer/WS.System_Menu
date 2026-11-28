"""Tudo o que depende do sistema operacional fica isolado aqui.

Observação: este módulo se chama ``menu_core.platform``; dentro do pacote,
``import platform`` (absoluto) continua resolvendo para a biblioteca padrão.
"""

from __future__ import annotations

import codecs
import os
import signal
import sys

IS_WINDOWS = os.name == "nt"

# Caracteres "especiais" do tema; se o stdout não consegue codificá-los,
# o renderer usa a versão ASCII.
_PROBE = "┌─└►⚛"


def os_name() -> str:
    """Nome amigável do SO (Linux, Windows, macOS...)."""
    import platform as _stdplatform  # biblioteca padrão

    name = _stdplatform.system() or sys.platform
    return {"Darwin": "macOS"}.get(name, name)


def enable_windows_vt() -> bool:
    """Ativa ENABLE_VIRTUAL_TERMINAL_PROCESSING no console do Windows.

    Retorna True se as sequências ANSI vão funcionar. Em consoles antigos
    (anteriores ao Windows 10 1511) SetConsoleMode falha e devolvemos False,
    o que faz o chamador desligar as cores.
    """
    if not IS_WINDOWS:
        return True
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = wintypes.DWORD()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False  # não é console (redirecionado) ou handle inválido
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        if mode.value & ENABLE_VIRTUAL_TERMINAL_PROCESSING:
            return True
        return bool(kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING))
    except (OSError, AttributeError, ValueError):
        return False


def _translit_errors(exc: UnicodeEncodeError):
    """Tratador de erro de codec: "Opção" -> "Opcao" em vez de "Op??o".

    NFKD separa a letra do acento; ficamos só com a parte ASCII. O que não
    tem equivalente (⚛, ┌...) vira "?"; esses o renderer já evita no modo ASCII.
    """
    import unicodedata

    chunk = exc.object[exc.start:exc.end]
    out = "".join(
        unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode() or "?"
        for ch in chunk
    )
    return out, exc.end


codecs.register_error("menu_translit", _translit_errors)


def setup_utf8() -> None:
    """Força UTF-8 no stdout/stdin quando possível, sem nunca quebrar na escrita.

    No Linux respeitamos o locale. Atenção: o Python 3.7+ converte LANG=C em
    C.UTF-8 (PEP 538); o fallback aparece com locales não UTF-8 de verdade
    (ex.: pt_BR.ISO-8859-1) ou PYTHONIOENCODING=ascii.
    No Windows o console já usa WriteConsoleW; reconfigurar ajuda quando a
    saída é redirecionada (por padrão seria cp1252).
    """
    # PYTHONIOENCODING definido pelo usuário é uma escolha explícita: respeitamos.
    force_utf8 = IS_WINDOWS and not os.environ.get("PYTHONIOENCODING")
    for stream in (sys.stdout, sys.stderr):
        if not hasattr(stream, "reconfigure"):
            continue
        try:
            if force_utf8:
                stream.reconfigure(encoding="utf-8", errors="replace")
            else:
                stream.reconfigure(errors="menu_translit")
        except (ValueError, OSError):
            pass
    if force_utf8 and hasattr(sys.stdin, "reconfigure"):
        try:
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def supports_unicode(stream=None, charset: str = "auto") -> bool:
    """Decide entre caracteres Unicode e fallback ASCII.

    Prioridade: variável MENU_ASCII=1 > configuração ``charset`` > detecção.
    A detecção só olha a codificação do stream; ela não sabe se a fonte do
    terminal tem o glifo (ex.: ⚛ no CMD com Consolas). Para esses casos,
    use ``charset = "ascii"`` ou MENU_ASCII=1.
    """
    if os.environ.get("MENU_ASCII"):
        return False
    if charset == "ascii":
        return False
    if charset == "utf8":
        return True
    stream = stream or sys.stdout
    encoding = getattr(stream, "encoding", None) or "ascii"
    try:
        _PROBE.encode(encoding)
        return True
    except (UnicodeEncodeError, LookupError):
        return False


def is_tty(stream=None) -> bool:
    stream = stream or sys.stdout
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


def clear_screen(enabled: bool = True) -> None:
    """Limpa a tela com ANSI (sem chamar ``cls``/``clear`` via shell).

    Só faz algo em TTY: em pipes e testes a limpeza viraria lixo na saída.
    """
    if not enabled or not is_tty():
        return
    # 2J limpa, 3J limpa o scrollback, H volta ao topo.
    sys.stdout.write("\033[2J\033[3J\033[H")
    sys.stdout.flush()


class Terminated(BaseException):
    """Levantada pelo handler de SIGTERM/SIGBREAK para sair pelo caminho normal.

    Herda de BaseException (como KeyboardInterrupt) para que um
    ``except Exception`` dentro de um módulo não engula o sinal.
    """


def install_signal_handlers() -> None:
    """SIGTERM (e SIGBREAK no Windows) viram exceção tratada pelo laço.

    Ctrl+C continua sendo KeyboardInterrupt (comportamento padrão do Python).

    Windows: SIGTERM só é entregue se o próprio processo chamar
    ``signal.raise_signal``; ``taskkill /F`` e o Gerenciador de Tarefas usam
    TerminateProcess, que mata o processo sem chamar handler nenhum.
    Ctrl+Break chega como SIGBREAK, que tratamos igual a SIGTERM.
    """

    def _handler(signum, frame):  # noqa: ARG001
        raise Terminated(signum)

    for name in ("SIGTERM", "SIGBREAK", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, _handler)
        except (ValueError, OSError):
            pass  # fora da thread principal: ignora
