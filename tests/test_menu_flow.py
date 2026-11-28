import sys
import unittest

from menu_core import menu as menu_mod
from menu_core.platform import Terminated

from .support import config, make_app, raw


def module():
    # O módulo de fixture é carregado pelo framework como menu_modules.sample.
    return sys.modules["menu_modules.sample"]


class NavigationFlowTests(unittest.TestCase):
    def test_enter_submenu_back_and_exit(self):
        app, script, _ = make_app("/info", "deep", "/back", "/back", "/exit")
        self.assertEqual(app.run(), menu_mod.EXIT_OK)
        self.assertEqual(len(app.stack), 1)

    def test_menu_jumps_to_root_from_any_depth(self):
        app, _, _ = make_app("info", "3", "/menu")
        app.run()  # termina com EOF depois do roteiro
        self.assertEqual(len(app.stack), 1)

    def test_back_at_root_is_harmless(self):
        app, _, _ = make_app("/back", "/back", "/exit")
        self.assertEqual(app.run(), 0)

    def test_stack_not_recursion(self):
        # 2000 idas e voltas: com recursão (como no original) estouraria a pilha.
        answers = ["info", "/menu"] * 2000 + ["/exit"]
        app, _, _ = make_app(*answers)
        self.assertEqual(app.run(), 0)

    def test_breadcrumb_in_prompt(self):
        app, script, out = make_app("info", "deep", "/exit")
        app.run()
        self.assertIn("[Home/Information Gathering/Deep]:", out.getvalue())

    def test_invalid_input_shows_message_and_continues(self):
        app, script, out = make_app("lixo", "99", "/exit")
        self.assertEqual(app.run(), 0)
        self.assertEqual(out.getvalue().count("Opção inválida"), 2)

    def test_help_and_empty(self):
        app, _, out = make_app("", "/help", "/exit")
        self.assertEqual(app.run(), 0)
        self.assertIn("/back, /menu, /exit", out.getvalue())

    def test_exit_item(self):
        app, _, _ = make_app("quit-now")
        self.assertEqual(app.run(), 0)


class ActionFlowTests(unittest.TestCase):
    def test_action_runs_then_pauses(self):
        app, script, out = make_app("info", "1", "", "/exit")
        app.run()
        self.assertIn("hello ran", out.getvalue())
        self.assertIn("Pressione Enter", script.prompts[2])
        self.assertIn("Hello", module().CALLS)

    def test_exception_in_action_does_not_crash(self):
        app, _, out = make_app("info", "fails", "", "/exit")
        self.assertEqual(app.run(), 0)
        self.assertIn("ValueError: kaboom", out.getvalue())

    def test_systemexit_and_ctrl_c_inside_action_return_to_menu(self):
        data = raw()
        data["menu"]["items"][0]["items"] += [
            {"title": "Exits", "action": "sample:exits", "pause": False},
            {"title": "Int", "action": "sample:interrupted", "pause": False},
        ]
        app, _, out = make_app("info", "exits", "int", "/exit", cfg=config(data))
        self.assertEqual(app.run(), 0)
        self.assertIn("código 3", out.getvalue())
        self.assertIn("ação interrompida", out.getvalue())

    def test_command_with_placeholder(self):
        data = raw()
        data["menu"]["items"][1]["command"] = [sys.executable, "-c", "import sys; sys.exit(len(sys.argv))", "{word}"]
        app, script, out = make_app("echo", "a b; c", "", "/exit", cfg=config(data))
        app.run()
        self.assertIn("código 2", out.getvalue())  # argv = [-c, "a b; c"]: um só argumento

    def test_empty_placeholder_cancels(self):
        app, _, out = make_app("echo", "", "", "/exit")
        app.run()
        self.assertIn("comando cancelado", out.getvalue())


class TerminationTests(unittest.TestCase):
    def test_ctrl_c_at_prompt(self):
        app, _, out = make_app(KeyboardInterrupt)
        self.assertEqual(app.run(), menu_mod.EXIT_INTERRUPTED)
        self.assertIn("Ctrl+C", out.getvalue())

    def test_eof_at_prompt(self):
        app, _, out = make_app()
        self.assertEqual(app.run(), menu_mod.EXIT_OK)
        self.assertIn("Até mais", out.getvalue())

    def test_sigterm(self):
        app, _, _ = make_app(Terminated(15))
        self.assertEqual(app.run(), menu_mod.EXIT_TERMINATED)

    def test_sigterm_during_action_is_not_swallowed(self):
        app, _, _ = make_app("info", "1", Terminated(15))
        self.assertEqual(app.run(), menu_mod.EXIT_TERMINATED)


if __name__ == "__main__":
    unittest.main()
