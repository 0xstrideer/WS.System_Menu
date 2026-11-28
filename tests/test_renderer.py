import unittest

from menu_core.colors import Palette
from menu_core.helpers import strip_ansi, visible_len
from menu_core.renderer import Renderer

from .support import config, raw

WIDTHS = (40, 80, 120)


def make(cfg=None, unicode=True, colors=False):
    cfg = cfg or config()
    return Renderer(cfg, Palette(cfg.appearance.colors, enabled=colors), unicode=unicode), cfg


def full_screen(renderer, stack, width):
    lines = renderer.screen(stack, width)
    lines += renderer.prompt([m.title for m in stack], width)
    return lines


class WidthTests(unittest.TestCase):
    def test_no_line_exceeds_terminal_width(self):
        r, cfg = make()
        info = cfg.root.items[0]
        stacks = {"root": [cfg.root], "sub": [cfg.root, info], "deep": [cfg.root, info, info.items[2]]}
        for width in WIDTHS:
            for name, stack in stacks.items():
                for colors in (False, True):
                    r, _ = make(cfg, colors=colors)
                    with self.subTest(width=width, screen=name, colors=colors):
                        for line in full_screen(r, stack, width):
                            self.assertLess(visible_len(line), width, repr(strip_ansi(line)))

    def test_long_labels_are_truncated_at_40(self):
        data = raw()
        data["menu"]["items"][0]["items"][0]["title"] = "A" * 80
        cfg = config(data)
        r, _ = make(cfg)
        lines = r.entries(cfg.root.items[0], 1, 40)
        self.assertTrue(all(visible_len(line) < 40 for line in lines))
        self.assertIn("…", lines[0])

    def test_columns_adapt_to_width(self):
        data = raw()
        def rows(label_len, width):  # linhas usadas por 9 itens
            data["menu"]["items"][0]["items"] = [
                {"title": f"t{n}".ljust(label_len, "x"), "action": "sample:hello"} for n in range(9)]
            cfg = config(data)
            r, _ = make(cfg)
            return len(r._index_entries(cfg.root.items[0].items, width))
        self.assertEqual(rows(5, 40), 5)     # rótulos curtos: 2 colunas
        self.assertEqual(rows(20, 40), 9)    # rótulos longos: 1 coluna
        self.assertEqual(rows(20, 80), 5)    # 2 colunas
        self.assertEqual(rows(20, 120), 3)   # 3 colunas (máximo)
        self.assertEqual(rows(5, 120), 3)

    def test_banner_full_reduced_or_plain(self):
        # Com quebra de linha o valor é o próprio banner, não um caminho.
        cfg = config(raw(appearance={"banner": "X" * 70 + "\n"}))
        r, _ = make(cfg)
        self.assertIn("X" * 70, "\n".join(r.banner(120)))
        reduced = "\n".join(r.banner(40))
        self.assertNotIn("X" * 70, reduced)
        self.assertIn("|T|e|s|t|", reduced)          # nome em caixa +-+
        self.assertIn("Test", "\n".join(r.banner(8)))  # estreitíssimo: só o nome

    def test_banner_can_be_hidden(self):
        r, _ = make(config(raw(appearance={"show_banner": False, "show_version": False,
                                           "show_last_update": False})))
        text = "\n".join(r.banner(80))
        self.assertNotIn("@@@", text)
        self.assertNotIn("v1.0", text)


class ChanvyLookTests(unittest.TestCase):
    def test_main_menu_line_format(self):
        r, cfg = make()
        lines = [strip_ansi(l) for l in r.entries(cfg.root, 0, 80)]
        self.assertEqual(lines[0], "        [/info    ][[ Information Gathering ]] :")
        self.assertEqual(lines[-1].strip(), "[/exit    ][[         Sair          ]] :")

    def test_submenu_line_format_and_footer(self):
        r, cfg = make()
        info = cfg.root.items[0]
        lines = [strip_ansi(l) for l in r.entries(info, 1, 40)]
        self.assertTrue(lines[0].startswith(" [1][[ Hello"))
        self.assertTrue(lines[0].endswith("]] :"))
        self.assertIn("[/menu]", lines[-1])
        deep = [strip_ansi(l) for l in r.entries(info.items[2], 2, 80)]
        self.assertIn("[/back]", deep[-2])  # voltar só aparece a partir do 2º nível

    def test_boxed_header(self):
        r, _ = make()
        self.assertEqual(r.boxed_title("Ab Cd", 80), ["+-+-+ +-+-+", "|A|b| |C|d|", "+-+-+ +-+-+"])

    def test_prompt_two_lines(self):
        r, cfg = make()
        line1, line2 = r.prompt(["Home"], 80)
        self.assertEqual(line1, " ┌─[Test ]──[~]─[Home]:")
        self.assertEqual(line2, " └─────► ")

    def test_prompt_truncates_path_from_left(self):
        r, _ = make()
        line1, _ = r.prompt(["Home", "Information Gathering", "Very Deep Submenu"], 40)
        self.assertLess(len(line1), 40)
        self.assertTrue(line1.endswith("Submenu]:"))

    def test_colors_follow_palette(self):
        r, cfg = make(colors=True)
        line = r.entries(cfg.root, 0, 80)[0]
        self.assertIn("\033[1;31m[/info", line)   # vermelho
        self.assertIn("\033[1;33m[[ ", line)      # amarelo
        self.assertIn("\033[1;37m", line)         # branco
        prompt = r.prompt(["Home"], 80)[0]
        self.assertIn("\033[1;32m ┌─[", prompt)   # verde

    def test_no_ansi_when_colors_disabled(self):
        r, cfg = make(colors=False)
        self.assertNotIn("\033", "\n".join(full_screen(r, [cfg.root], 80)))


class AsciiFallbackTests(unittest.TestCase):
    def test_no_non_ascii_symbols(self):
        r, cfg = make(unicode=False)
        text = "\n".join(full_screen(r, [cfg.root, cfg.root.items[0]], 80))
        text += "\n".join(r.banner(80))
        for symbol in "⚛┌└─►…":
            self.assertNotIn(symbol, text)
        self.assertIn(" +-[Test ]--[~]-[Home/Information Gathering]:", text)
        self.assertIn(" +-----> ", text)
        self.assertIn("Tools: * 4", text)

    def test_ascii_screen_is_encodable_in_ascii(self):
        cfg = config(raw(app={"name": "Test", "description": "plain"}))
        r, _ = make(cfg, unicode=False)
        "\n".join(full_screen(r, [cfg.root], 40)).replace("Opção", "").encode("ascii")


if __name__ == "__main__":
    unittest.main()
