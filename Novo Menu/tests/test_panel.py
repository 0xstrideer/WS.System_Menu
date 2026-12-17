import unittest

from menu_core.colors import Palette
from menu_core.helpers import display_width, strip_ansi
from menu_core.panel import PanelRenderer
from menu_core.renderer import create_renderer

from .support import config, make_app, raw

WIDTHS = (40, 80, 120)
BANNER = "██╗  ██╗\n╚═╝  ╚═╝\n"
LOGO = "⢰⡶⠶⢶⡆\n⢸⡇ ⢸⡇\n⠈⠳⠶⠞⠁\n"


def panel_cfg(**appearance):
    app = {"name": "WS.System", "prompt_name": "WS㉿System"}
    return config(raw(app=app, appearance={"theme": "panel", "banner": BANNER, "logo": LOGO, **appearance}))


FAKE_INFO = [("OS", "TestOS 1.0 x86_64"), ("Host", "Gabriel Strider"), ("CPU", "Fake CPU (8)"),
             ("Local IP (eth0)", "10.0.0.2")]


def make(cfg=None, unicode=True, colors=False):
    cfg = cfg or panel_cfg()
    r = create_renderer(cfg, Palette(cfg.appearance.colors, enabled=colors), unicode=unicode)
    r.sysinfo = lambda: list(FAKE_INFO)  # dados fixos: o teste não depende da máquina
    return r, cfg


def full(r, stack, width):
    return r.screen(stack, width) + list(r.prompt([m.title for m in stack], width))


class PanelLayoutTests(unittest.TestCase):
    def test_factory_picks_panel(self):
        r, _ = make()
        self.assertIsInstance(r, PanelRenderer)

    def test_no_line_exceeds_terminal_width(self):
        cfg = panel_cfg()
        info = cfg.root.items[0]
        for width in WIDTHS:
            for stack in ([cfg.root], [cfg.root, info], [cfg.root, info, info.items[2]]):
                for colors in (False, True):
                    r, _ = make(cfg, colors=colors)
                    with self.subTest(width=width, depth=len(stack), colors=colors):
                        for line in full(r, stack, width):
                            self.assertLess(display_width(line), width, repr(strip_ansi(line)))

    def test_panel_rows_have_equal_width(self):
        r, cfg = make()
        lines = r.screen([cfg.root], 80)
        box = [l for l in lines if l and l[0] in "╭│╰"]
        self.assertGreater(len(box), 5)
        self.assertEqual({display_width(l) for l in box}, {79})

    def test_home_shows_banner_logo_title_and_sysinfo(self):
        r, cfg = make()
        text = "\n".join(r.screen([cfg.root], 80))
        self.assertIn("██╗  ██╗", text)
        self.assertIn("⢰⡶⠶⢶⡆", text)
        self.assertIn("╭── WS.System v1.0 (2026-01-01) · @me · desc ", text)
        self.assertIn("OS: TestOS 1.0 x86_64", text)
        self.assertIn("Host: Gabriel Strider", text)
        self.assertIn("Local IP (eth0): 10.0.0.2", text)
        self.assertNotIn("Ferramentas", text)  # lista de ferramentas deu lugar às informações

    def test_home_menu_line_lists_options_and_commands(self):
        r, cfg = make()
        flat = " ".join("\n".join(r.screen([cfg.root], 120)).split())
        self.assertIn("/info Information Gathering ► · /echo Echo · /quit-now Quit · /help ajuda · /exit sair", flat)

    def test_menu_line_wraps_between_options(self):
        r, cfg = make()
        rows = r._wrap(r._menu_groups(cfg.root, 0), 30)
        self.assertGreater(len(rows), 2)
        for row in rows:
            self.assertLessEqual(sum(display_width(t) for _, t in row), 30)

    def test_sysinfo_can_be_disabled(self):
        r, cfg = make(config(raw(app={"name": "X"}, appearance={"theme": "panel"}, system={"enabled": False})))
        self.assertNotIn("TestOS", "\n".join(r.screen([cfg.root], 80)))

    def test_logo_hidden_when_narrow(self):
        r, cfg = make()
        self.assertNotIn("⢰⡶", "\n".join(r.screen([cfg.root], 40)))

    def test_long_rows_are_truncated(self):
        r, cfg = make()
        r.sysinfo = lambda: [("CPU", "X" * 200)]
        lines = r.screen([cfg.root], 80)
        self.assertTrue(any("…" in l for l in lines))
        self.assertTrue(all(display_width(l) < 80 for l in lines))

    def test_submenu_lists_padded_index_and_description(self):
        data = raw(app={"name": "X"}, appearance={"theme": "panel"})
        data["menu"]["items"][0]["items"][0]["description"] = "diz oi"
        r, cfg = make(config(data))
        info = cfg.root.items[0]
        text = "\n".join(r.screen([cfg.root, info], 80))
        self.assertIn("╭── Home / Information Gathering ", text)
        self.assertIn("[01] · Hello  — diz oi", text)  # descrições alinhadas pelo maior título
        self.assertIn("[02] · Fails", text)
        self.assertIn("[03] · Deep ►", text)
        self.assertIn("/menu home · /help ajuda · /exit sair", text)
        self.assertNotIn("/back", text)
        deep = "\n".join(r.screen([cfg.root, info, info.items[2]], 80))
        self.assertIn("/back voltar", deep)

    def test_banner_shading_colors(self):
        r, cfg = make(colors=True)
        first = r.screen([cfg.root], 80)[0]
        self.assertIn("\033[1;37m██", first)  # cheio em "art" (branco)
        self.assertIn("\033[90m╗", first)     # sombra em "muted" (cinza)


class PanelPromptTests(unittest.TestCase):
    def test_prompt_uses_prompt_name_without_space(self):
        r, _ = make()
        line1, line2 = r.prompt(["Home"], 80)
        self.assertEqual(line1, " ┌─[WS㉿System]──[~]─[Home]:")
        self.assertEqual(line2, " └─────► ")

    def test_prompt_falls_back_to_name(self):
        r, _ = make(config(raw(appearance={"theme": "panel"})))
        self.assertEqual(r.prompt(["Home"], 80)[0], " ┌─[Test]──[~]─[Home]:")

    def test_chanvy_keeps_its_space_and_also_uses_prompt_name(self):
        cfg = config(raw(app={"prompt_name": "A㉿B"}))
        r = create_renderer(cfg, Palette(enabled=False))
        self.assertEqual(r.prompt(["Home"], 80)[0], " ┌─[A㉿B ]──[~]─[Home]:")


class PanelColorTests(unittest.TestCase):
    def test_prompt_frame_white_and_texts_red(self):
        r, _ = make(panel_cfg(accent="white"), colors=True)
        line1, line2 = r.prompt(["Home"], 80)
        white, red = "[1;37m", "[1;31m"
        self.assertEqual(line1, f"{white} ┌─[[0m{red}WS㉿System[0m{white}]──[[0m{red}~[0m"
                                f"{white}]─[[0m{red}Home[0m{white}]:[0m")
        self.assertEqual(line2, f"{white} └─────► [0m")

    def test_info_messages_follow_info_color(self):
        app, _, out = make_app("/help", cfg=config(raw(appearance={"info": "red"})), colors=True)
        app.run()
        text = out.getvalue()
        self.assertIn("[1;31m [*] Digite o número", text)
        app, _, out = make_app("xyz", cfg=config(raw(appearance={"info": "red"})), colors=True)
        app.run()
        self.assertIn("[1;33m [!] Opção inválida", out.getvalue())  # aviso continua amarelo


class PanelAsciiTests(unittest.TestCase):
    def test_ascii_mode_has_only_ascii_symbols(self):
        r, cfg = make(unicode=False)
        text = "\n".join(full(r, [cfg.root], 80) + full(r, [cfg.root, cfg.root.items[0]], 80))
        for symbol in "⚛┌└─►…╭╮╰╯│·㉿█⢰":
            self.assertNotIn(symbol, text)
        self.assertIn(" +-[WS@System]--[~]-[Home]:", text)
        self.assertIn("|W|S|.|S|y|s|t|e|m|", text)  # banner Unicode vira nome em caixa
        text.replace("Opção", "").replace("ações", "").replace("Módulos", "").replace("não", "").encode("ascii")


class PanelFlowTests(unittest.TestCase):
    def test_navigation_works_with_panel(self):
        cfg = panel_cfg(show_logo=False)
        cfg.system.enabled = False  # sem consultar a máquina durante o teste
        app, script, out = make_app("info", "1", "", "/exit", cfg=cfg)
        self.assertEqual(app.run(), 0)
        self.assertIn("╭── Home / Information Gathering", out.getvalue())
        self.assertTrue(script.prompts[0].startswith(" └─────►"))


if __name__ == "__main__":
    unittest.main()
