"""Zalgo Generator: transforma um texto em "texto amaldiçoado" (Z̷̢a̶l̴g̸o̵).

O efeito vem de caracteres Unicode combinantes (U+0300-U+036F), que o
terminal desenha em cima, no meio e embaixo da letra anterior.
"""

import random
import subprocess
import sys

UP = [chr(c) for c in range(0x0300, 0x0316)] + [chr(c) for c in (0x033D, 0x033E, 0x033F, 0x0346, 0x034A, 0x034B, 0x034C, 0x0350, 0x0351, 0x0352, 0x0357, 0x035B, 0x0363, 0x0364, 0x0365, 0x0366, 0x0367, 0x0368, 0x0369, 0x036A, 0x036B, 0x036C, 0x036D, 0x036E, 0x036F)]
MID = [chr(c) for c in (0x0334, 0x0335, 0x0336, 0x0337, 0x0338, 0x0315, 0x031B, 0x0340, 0x0341, 0x0358, 0x0321, 0x0322, 0x0327, 0x0328, 0x0360, 0x0362)]
DOWN = [chr(c) for c in range(0x0316, 0x0334) if c not in (0x031B, 0x0321, 0x0322, 0x0327, 0x0328)] + [chr(c) for c in (0x0339, 0x033A, 0x033B, 0x033C, 0x0345, 0x0347, 0x0348, 0x0349, 0x034D, 0x034E, 0x0353, 0x0354, 0x0355, 0x0356, 0x0359, 0x035A)]

LEVELS = {"1": (1, 3), "2": (3, 7), "3": (6, 14)}  # (mín, máx) marcas por direção


def zalgo(text: str, level: str = "2", rng=random) -> str:
    low, high = LEVELS.get(level, LEVELS["2"])
    out = []
    for ch in text:
        out.append(ch)
        if ch.isspace():
            continue
        for marks, scale in ((UP, 1), (MID, 0.3), (DOWN, 1)):
            count = round(rng.randint(low, high) * scale)
            out.extend(rng.choice(marks) for _ in range(count))
    return "".join(out)


def copy_to_clipboard(text: str) -> bool:
    """Copia para a área de transferência. Devolve False se não conseguir."""
    try:
        if sys.platform == "win32":
            return _copy_windows(text)
        for argv in (["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "-ib"]):
            try:
                subprocess.run(argv, input=text.encode("utf-8"), check=True, timeout=3)
                return True
            except (OSError, subprocess.SubprocessError):
                continue
    except Exception:
        pass
    return False


def _copy_windows(text: str) -> bool:
    import ctypes
    from ctypes import wintypes

    user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalAlloc.argtypes = (wintypes.UINT, ctypes.c_size_t)
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = (wintypes.HGLOBAL,)
    kernel32.GlobalUnlock.argtypes = (wintypes.HGLOBAL,)
    user32.SetClipboardData.argtypes = (wintypes.UINT, wintypes.HANDLE)

    data = text.encode("utf-16-le") + b"\x00\x00"
    if not user32.OpenClipboard(None):
        return False
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        ptr = kernel32.GlobalLock(handle)
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(handle)
        return bool(user32.SetClipboardData(13, handle))  # CF_UNICODETEXT
    finally:
        user32.CloseClipboard()


def run(ctx):
    text = ctx.ask(" Texto: ")
    if not text:
        ctx.msg.warning("nenhum texto digitado")
        return
    level = ctx.ask(" Intensidade [1] leve  [2] média  [3] caótica (Enter = 2): ") or "2"
    if level not in LEVELS:
        ctx.msg.warning(f"intensidade '{level}' inválida, usando 2")
        level = "2"

    result = zalgo(text, level)
    print()
    print(f"  {result}")
    print()
    if copy_to_clipboard(result):
        ctx.msg.success("copiado para a área de transferência")
    else:
        ctx.msg.info("não foi possível copiar automaticamente; selecione o texto acima")
