import unittest

from menu_core.navigation import interpret

from .support import config


class InterpretTests(unittest.TestCase):
    def setUp(self):
        self.items = config().root.items

    def test_slug_with_and_without_slash(self):
        for text in ("/info", "info", "  INFO  ", "/ info"):
            with self.subTest(text=text):
                choice = interpret(text, self.items)
                self.assertEqual(choice.kind, "select")
                self.assertEqual(choice.item.slug, "info")

    def test_alias(self):
        self.assertEqual(interpret("ig", self.items).item.slug, "info")
        self.assertEqual(interpret("/ig", self.items).item.slug, "info")

    def test_number_is_one_based(self):
        self.assertEqual(interpret("1", self.items).item.slug, "info")
        self.assertEqual(interpret("/2", self.items).item.slug, "echo")

    def test_number_out_of_range(self):
        for text in ("0", "4", "99"):
            self.assertEqual(interpret(text, self.items).kind, "invalid")

    def test_builtin_commands(self):
        cases = {"/exit": "exit", "sair": "exit", "/menu": "home", "menu": "home",
                 "/back": "back", "voltar": "back", "..": "back", "/help": "help", "?": "help"}
        for text, kind in cases.items():
            with self.subTest(text=text):
                self.assertEqual(interpret(text, self.items).kind, kind)

    def test_empty_and_garbage(self):
        self.assertEqual(interpret("", self.items).kind, "empty")
        self.assertEqual(interpret("   ", self.items).kind, "empty")
        self.assertEqual(interpret("nope", self.items).kind, "invalid")
        self.assertEqual(interpret("/", self.items).kind, "invalid")
        self.assertEqual(interpret("1.5", self.items).kind, "invalid")


class BomTests(unittest.TestCase):
    def test_powershell_bom_is_removed(self):
        from menu_core.helpers import clean_input
        self.assertEqual(clean_input("\ufeff/exit\r"), "/exit")


if __name__ == "__main__":
    unittest.main()
