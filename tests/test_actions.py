import sys
import unittest
from unittest import mock

from menu_core import actions

from .support import FIXTURES

MODULES = FIXTURES / "modules"


class LoadFunctionTests(unittest.TestCase):
    def test_resolves_function(self):
        func = actions.load_function(MODULES, "sample:hello")
        self.assertTrue(callable(func))
        self.assertIs(func, actions.load_function(MODULES, "sample:hello"))  # cache

    def test_errors_are_friendly(self):
        cases = {
            "missing:hello": "não encontrado",
            "sample:nope": "não existe",
            "sample:not_callable": "não existe",
            "broken_import:x": "erro ao importar",
        }
        for spec, fragment in cases.items():
            with self.subTest(spec=spec):
                with self.assertRaises(actions.ActionError) as cm:
                    actions.load_function(MODULES, spec)
                self.assertIn(fragment, str(cm.exception))


class CommandTests(unittest.TestCase):
    def test_placeholders_in_order_without_duplicates(self):
        self.assertEqual(actions.placeholders("x {b} {a} {b}"), ["b", "a"])
        self.assertEqual(actions.placeholders(["x", "{t}", "--{t}"]), ["t"])
        self.assertEqual(actions.placeholders("plain"), [])

    def test_value_is_one_argument_no_injection(self):
        argv = actions.build_argv("nmap -sn {target}", {"target": "1.2.3.4; rm -rf / && echo"})
        self.assertEqual(argv, ["nmap", "-sn", "1.2.3.4; rm -rf / && echo"])

    def test_list_form(self):
        self.assertEqual(actions.build_argv(["a b", "{x}"], {"x": "y z"}), ["a b", "y z"])

    def test_quoted_string(self):
        self.assertEqual(actions.split_command('tool "two words" x'), ["tool", "two words", "x"])

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_windows_backslashes_preserved(self):
        self.assertEqual(actions.split_command(r"C:\tools\x.exe -v"), [r"C:\tools\x.exe", "-v"])

    def test_run_command_returns_exit_code_and_never_uses_shell(self):
        with mock.patch("subprocess.run", wraps=actions.subprocess.run) as run:
            code = actions.run_command([sys.executable, "-c", "raise SystemExit(7)"])
        self.assertEqual(code, 7)
        self.assertNotIn("shell", run.call_args.kwargs)
        self.assertIsInstance(run.call_args.args[0], list)

    def test_missing_program(self):
        with self.assertRaises(actions.ActionError) as cm:
            actions.run_command(["definitely-not-a-real-program-xyz"])
        self.assertIn("não encontrado", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
