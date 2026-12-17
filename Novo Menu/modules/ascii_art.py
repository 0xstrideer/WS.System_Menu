"""ASCII Generator: converte uma imagem .png em arte de texto.

Modos:
  1. ASCII     caracteres " .:-=+*#%@" conforme o brilho
  2. Braille   pontos ⣿ (2x4 pontos por caractere, mais detalhe)
  3. Braille   com pontilhado (Atkinson), bom para fotos e degradês

O PNG é lido aqui mesmo, só com a biblioteca padrão (zlib), sem Pillow.
Aceita PNG de 1 a 16 bits, em tons de cinza, RGB, paleta e com transparência
(a transparência vira fundo escuro). PNG entrelaçado não é suportado.
"""

import struct
import zlib
from pathlib import Path

ASCII_RAMP = " .:-=+*#%@"   # do escuro ao claro (terminal de fundo escuro)
CHAR_ASPECT = 0.5            # um caractere tem ~2x mais altura que largura
BRAILLE_BITS = ((0, 0, 0x01), (0, 1, 0x02), (0, 2, 0x04), (1, 0, 0x08),
                (1, 1, 0x10), (1, 2, 0x20), (0, 3, 0x40), (1, 3, 0x80))


class ImageError(Exception):
    pass


# ---------------------------------------------------------------- PNG

def read_png(path: Path) -> tuple[int, int, list[list[float]]]:
    """Devolve (largura, altura, brilho 0..1 por pixel)."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ImageError("o arquivo não é um PNG")
    pos, idat, palette, trns, header = 8, [], None, None, None
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = [tuple(body[i:i + 3]) for i in range(0, len(body), 3)]
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
    if header is None:
        raise ImageError("PNG sem cabeçalho IHDR")
    width, height, depth, ctype, _, _, interlace = header
    if interlace:
        raise ImageError("PNG entrelaçado não é suportado; salve a imagem sem entrelaçamento")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None:
        raise ImageError(f"tipo de cor {ctype} desconhecido")

    raw = zlib.decompress(b"".join(idat))
    bits_px = channels * depth
    stride = (width * bits_px + 7) // 8
    bpp = max(1, bits_px // 8)
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(height):
        filt, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        _unfilter(filt, line, prev, bpp)
        rows.append(line)
        prev = line

    lum = []
    for line in rows:
        samples = _samples(line, width * channels, depth)
        out = []
        for x in range(width):
            px = samples[x * channels:(x + 1) * channels]
            out.append(_brightness(px, ctype, depth, palette, trns))
        lum.append(out)
    return width, height, lum


def _unfilter(filt: int, line: bytearray, prev: bytearray, bpp: int) -> None:
    if filt == 0:
        return
    n = len(line)
    if filt == 2:
        for x in range(n):
            line[x] = (line[x] + prev[x]) & 255
        return
    for x in range(n):
        a = line[x - bpp] if x >= bpp else 0
        if filt == 1:
            line[x] = (line[x] + a) & 255
        elif filt == 3:
            line[x] = (line[x] + ((a + prev[x]) >> 1)) & 255
        elif filt == 4:
            b, c = prev[x], prev[x - bpp] if x >= bpp else 0
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        else:
            raise ImageError(f"filtro PNG {filt} inválido")


def _samples(line: bytearray, count: int, depth: int) -> list[int]:
    if depth == 8:
        return list(line[:count])
    if depth == 16:
        return [line[k] << 8 | line[k + 1] for k in range(0, count * 2, 2)]
    per_byte, mask = 8 // depth, (1 << depth) - 1
    out = []
    for byte in line:
        for k in range(per_byte):
            out.append(byte >> (8 - depth * (k + 1)) & mask)
    return out[:count]


def _brightness(px, ctype, depth, palette, trns) -> float:
    top = (1 << depth) - 1
    alpha = 1.0
    if ctype == 3:  # paleta
        index = px[0]
        r, g, b = palette[index] if palette and index < len(palette) else (0, 0, 0)
        if trns and index < len(trns):
            alpha = trns[index] / 255
        rgb = (r / 255, g / 255, b / 255)
    elif ctype in (0, 4):
        v = px[0] / top
        rgb = (v, v, v)
        if ctype == 4:
            alpha = px[1] / top
    else:
        rgb = (px[0] / top, px[1] / top, px[2] / top)
        if ctype == 6:
            alpha = px[3] / top
    lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    return lum * alpha  # transparente = fundo escuro


# ---------------------------------------------------------------- conversão

def resample(lum, width, height, cols, rows) -> list[list[float]]:
    """Média de cada bloco (reduz) ou vizinho mais próximo (amplia)."""
    out = []
    for r in range(rows):
        y0, y1 = r * height // rows, max(r * height // rows + 1, (r + 1) * height // rows)
        line = []
        for c in range(cols):
            x0, x1 = c * width // cols, max(c * width // cols + 1, (c + 1) * width // cols)
            total = sum(sum(lum[y][x0:x1]) for y in range(y0, y1))
            line.append(total / ((y1 - y0) * (x1 - x0)))
        out.append(line)
    return out


def to_ascii(grid, invert=False) -> list[str]:
    ramp = ASCII_RAMP[::-1] if invert else ASCII_RAMP
    top = len(ramp) - 1
    return ["".join(ramp[round(v * top)] for v in line).rstrip() for line in grid]


def to_braille(grid, invert=False, dither=False) -> list[str]:
    h, w = len(grid), len(grid[0])
    values = [[(1 - v if invert else v) for v in line] for line in grid]
    if dither:
        dots = _atkinson(values)
    else:
        mean = sum(map(sum, values)) / (w * h)
        dots = [[v > mean for v in line] for line in values]
    out = []
    for cy in range(0, h - h % 4, 4):
        row = ""
        for cx in range(0, w - w % 2, 2):
            code = sum(bit for dx, dy, bit in BRAILLE_BITS if dots[cy + dy][cx + dx])
            row += chr(0x2800 + code) if code else " "
        out.append(row.rstrip())
    return out


def _atkinson(values):
    h, w = len(values), len(values[0])
    v = [line[:] for line in values]
    dots = [[False] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            on = v[y][x] >= 0.5
            dots[y][x] = on
            err = (v[y][x] - (1.0 if on else 0.0)) / 8
            for dx, dy in ((1, 0), (2, 0), (-1, 1), (0, 1), (1, 1), (0, 2)):
                if 0 <= x + dx < w and y + dy < h:
                    v[y + dy][x + dx] += err
    return dots


def convert(path: Path, cols: int, mode: str = "1", invert: bool = False) -> list[str]:
    width, height, lum = read_png(path)
    if mode == "1":
        rows = max(1, round(cols * height / width * CHAR_ASPECT))
        return to_ascii(resample(lum, width, height, cols, rows), invert)
    dot_cols = cols * 2
    dot_rows = max(4, round(dot_cols * height / width / 4) * 4)
    grid = resample(lum, width, height, dot_cols, dot_rows)
    return to_braille(grid, invert, dither=(mode == "3"))


# ---------------------------------------------------------------- menu

def run(ctx):
    raw = ctx.ask(" Caminho da imagem .png (pode arrastar o arquivo aqui): ")
    path = Path(raw.strip().strip('"').strip("'")).expanduser()
    if not raw:
        ctx.msg.warning("nenhum caminho informado")
        return
    if not path.is_file():
        ctx.msg.error(f"arquivo não encontrado: {path}")
        return

    mode = ctx.ask(" Modo [1] ASCII  [2] Braille  [3] Braille pontilhado (Enter = 1): ") or "1"
    if mode not in ("1", "2", "3"):
        ctx.msg.warning(f"modo '{mode}' inválido, usando 1")
        mode = "1"
    answer = ctx.ask(" Largura em caracteres (Enter = 80): ") or "80"
    if not answer.isdigit() or not 10 <= int(answer) <= 400:
        ctx.msg.warning("largura deve ser um número entre 10 e 400; usando 80")
        answer = "80"
    invert = ctx.confirm("Inverter claro/escuro (para fundo claro)?", default=False)

    ctx.msg.info("convertendo... (imagens grandes podem levar alguns segundos)")
    try:
        lines = convert(path, int(answer), mode, invert)
    except (ImageError, zlib.error, struct.error, IndexError) as exc:
        ctx.msg.error(f"não foi possível ler a imagem: {exc}")
        return

    print()
    print("\n".join(lines))
    print()
    if ctx.confirm("Salvar em um arquivo .txt?", default=False):
        suffix = {"1": "ascii", "2": "braille", "3": "braille"}[mode]
        out = path.with_name(f"{path.stem}.{suffix}.txt")
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        ctx.msg.success(f"salvo em {out}")
