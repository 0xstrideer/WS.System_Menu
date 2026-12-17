"""Testes das ferramentas em modules/ (zalgo e ascii_art)."""

import importlib.util
import random
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from menu_core.config import load as load_config
from menu_core.navigation import interpret

from .support import ROOT


def load(name):
    spec = importlib.util.spec_from_file_location(f"tool_{name}", ROOT / "modules" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


zalgo = load("zalgo")
ascii_art = load("ascii_art")


def write_png(path, width, height, pixel, ctype=2):
    """PNG 8 bits mínimo, com filtro Sub; ``pixel(x, y)`` devolve a tupla de canais."""
    bpp = len(pixel(0, 0))
    raw = b""
    for y in range(height):
        line = bytes(c for x in range(width) for c in pixel(x, y))
        line = bytes((line[i] - (line[i - bpp] if i >= bpp else 0)) & 255 for i in range(len(line)))
        raw += b"\x01" + line

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, ctype, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class ZalgoTests(unittest.TestCase):
    def test_keeps_base_text_and_adds_marks(self):
        out = zalgo.zalgo("Ola mundo", "2", random.Random(1))
        base = "".join(ch for ch in out if not 0x0300 <= ord(ch) <= 0x036F)
        self.assertEqual(base, "Ola mundo")
        self.assertGreater(len(out), len("Ola mundo") * 3)

    def test_intensity_grows(self):
        sizes = [len(zalgo.zalgo("abc", lvl, random.Random(7))) for lvl in ("1", "2", "3")]
        self.assertLess(sizes[0], sizes[1])
        self.assertLess(sizes[1], sizes[2])


class AsciiArtTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_reads_rgb_png_with_sub_filter(self):
        png = self.dir / "half.png"
        write_png(png, 8, 4, lambda x, y: (255, 255, 255) if x >= 4 else (0, 0, 0))
        w, h, lum = ascii_art.read_png(png)
        self.assertEqual((w, h), (8, 4))
        self.assertAlmostEqual(lum[0][0], 0.0)
        self.assertAlmostEqual(lum[0][7], 1.0)

    def test_ascii_mode_left_dark_right_bright(self):
        png = self.dir / "half.png"
        write_png(png, 40, 20, lambda x, y: (255, 255, 255) if x >= 20 else (0, 0, 0))
        lines = ascii_art.convert(png, 20, "1")
        self.assertEqual(len(lines), 5)  # 20 colunas * (20/40) * 0.5
        self.assertTrue(all(line == " " * 10 + "@" * 10 for line in lines))

    def test_invert_swaps_ramp(self):
        png = self.dir / "black.png"
        write_png(png, 10, 10, lambda x, y: (0, 0, 0))
        self.assertTrue(all(set(line) == {"@"} for line in ascii_art.convert(png, 10, "1", invert=True)))

    def test_braille_modes_and_transparency(self):
        png = self.dir / "alpha.png"  # RGBA: metade da direita transparente vira fundo escuro
        write_png(png, 16, 16, lambda x, y: (255, 255, 255, 255 if x < 8 else 0), ctype=6)
        for mode in ("2", "3"):
            lines = ascii_art.convert(png, 8, mode)
            self.assertTrue(lines)
            self.assertTrue(all(0x2800 <= ord(ch) <= 0x28FF or ch == " " for line in lines for ch in line))
            self.assertTrue(lines[0].startswith("⣿⣿⣿⣿"))
            self.assertEqual(len(lines[0]), 4)  # direita vazia (rstrip)

    def test_not_a_png(self):
        bad = self.dir / "x.png"
        bad.write_bytes(b"GIF89a")
        with self.assertRaises(ascii_art.ImageError):
            ascii_art.read_png(bad)


class ProjectMenuTests(unittest.TestCase):
    def test_tools_menu_opens_by_slug_alias_and_padded_number(self):
        root = load_config(ROOT / "config" / "menu.toml").root
        for typed in ("/tools", "ferramentas", "f", "1", "01"):
            self.assertEqual(interpret(typed, root.items).item.slug, "tools", typed)
        tools = root.items[0]
        self.assertEqual([it.action for it in tools.items], ["zalgo:run", "ascii_art:run"])
        self.assertEqual(interpret("02", tools.items).item.slug, "ascii")


if __name__ == "__main__":
    unittest.main()
