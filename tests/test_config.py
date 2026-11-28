import json
import tempfile
import unittest
from pathlib import Path

from menu_core.config import ConfigError, load, parse

from .support import FIXTURES, ROOT, config, raw


def errors_of(data) -> list[str]:
    with unittest.TestCase().assertRaises(ConfigError) as cm:
        parse(data, base_dir=FIXTURES)
    return cm.exception.errors


class ValidConfigTests(unittest.TestCase):
    def test_kinds_and_counts(self):
        cfg = config()
        info, echo, quit_ = cfg.root.items
        self.assertEqual(info.kind, "submenu")
        self.assertEqual(echo.kind, "command")
        self.assertEqual(quit_.kind, "exit")
        self.assertEqual(info.leaf_count(), 3)   # hello, fails, deep/leaf
        self.assertEqual(cfg.root.leaf_count(), 4)

    def test_defaults(self):
        cfg = config()
        self.assertEqual(cfg.appearance.theme, "chanvy")
        self.assertEqual(cfg.appearance.colors["primary"], "red")
        self.assertEqual(cfg.root.items[0].items[0].slug, "hello")  # derivado do título
        self.assertEqual(cfg.modules_dir, (FIXTURES / "modules").resolve())

    def test_derived_slug_avoids_reserved_words(self):
        data = raw()
        data["menu"]["items"].append({"title": "Voltar", "action": "back"})
        self.assertEqual(parse(data, base_dir=FIXTURES).root.items[-1].slug, "voltar-item")

    def test_inline_banner_and_banner_file(self):
        self.assertIn("@@@", config().appearance.banner)
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "b.txt").write_text("ART\n", encoding="utf-8")
            cfg = parse(raw(appearance={"banner": "b.txt"}), base_dir=Path(tmp))
            self.assertEqual(cfg.appearance.banner, "ART")


class InvalidConfigTests(unittest.TestCase):
    def test_missing_name_and_menu(self):
        errs = errors_of({"app": {}})
        self.assertTrue(any("app.name" in e for e in errs))
        self.assertTrue(any(e.startswith("menu") for e in errs))

    def test_unknown_keys_are_reported(self):
        errs = errors_of(raw(app={"nmae": "x"}))
        self.assertTrue(any("nmae" in e for e in errs))

    def test_bad_color_theme_charset(self):
        errs = errors_of(raw(appearance={"primary": "purple", "theme": "matrix", "charset": "latin1"}))
        self.assertEqual(len(errs), 3)

    def test_wrong_types(self):
        errs = errors_of(raw(appearance={"show_banner": "yes"}))
        self.assertIn("appearance.show_banner", errs[0])

    def test_item_needs_exactly_one_kind(self):
        data = raw()
        data["menu"]["items"].append({"title": "X", "action": "a:b", "command": "ls"})
        data["menu"]["items"].append({"title": "Y"})
        self.assertEqual(len(errors_of(data)), 2)

    def test_bad_action_spec(self):
        for spec in ("nocolon", "../evil:run", "mod:", "a:b:c"):
            data = raw()
            data["menu"]["items"].append({"title": "X", "action": spec})
            with self.subTest(spec=spec):
                self.assertTrue(any("action" in e for e in errors_of(data)))

    def test_duplicate_and_reserved_slugs(self):
        data = raw()
        data["menu"]["items"] += [
            {"title": "Dup", "slug": "info", "action": "a:b"},       # colide com slug
            {"title": "Dup2", "aliases": ["ig"], "action": "a:b"},  # colide com alias
            {"title": "Res", "slug": "exit", "action": "a:b"},      # reservado
            {"title": "Num", "slug": "42", "action": "a:b"},        # só número
            {"title": "Bad", "slug": "Com Espaço", "action": "a:b"},
        ]
        self.assertEqual(len(errors_of(data)), 5)

    def test_empty_submenu(self):
        data = raw()
        data["menu"]["items"].append({"title": "Empty", "items": []})
        self.assertTrue(any("lista não vazia" in e for e in errors_of(data)))

    def test_bad_placeholder(self):
        data = raw()
        data["menu"]["items"].append({"title": "C", "command": "echo {0} {a.b}"})
        self.assertTrue(errors_of(data))

    def test_missing_banner_file(self):
        errs = errors_of(raw(appearance={"banner": "nao-existe.txt"}))
        self.assertIn("banner", errs[0])

    def test_errors_include_nested_path(self):
        data = raw()
        data["menu"]["items"][0]["items"][2]["items"][0]["action"] = "bad"
        self.assertTrue(any(e.startswith("menu.items[0].items[2].items[0].action") for e in errors_of(data)))


class LoadFileTests(unittest.TestCase):
    def test_json_and_toml_are_equivalent(self):
        toml_text = (
            '[app]\nname = "Demo"\nauthor = "@me"\n\n'
            '[[menu.items]]\ntitle = "Tools"\nslug = "tools"\n\n'
            '  [[menu.items.items]]\n  title = "Hello"\n  action = "sample:hello"\n'
        )
        json_data = {"app": {"name": "Demo", "author": "@me"},
                     "menu": {"items": [{"title": "Tools", "slug": "tools",
                                         "items": [{"title": "Hello", "action": "sample:hello"}]}]}}
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "m.toml").write_text(toml_text, encoding="utf-8")
            Path(tmp, "m.json").write_text(json.dumps(json_data), encoding="utf-8")
            toml_cfg, json_cfg = load(Path(tmp, "m.toml")), load(Path(tmp, "m.json"))
        self.assertEqual(toml_cfg.root, json_cfg.root)
        self.assertEqual(toml_cfg.app, json_cfg.app)

    def test_project_config_is_valid(self):
        cfg = load(ROOT / "config/menu.toml")
        self.assertTrue(cfg.modules_dir.is_dir(), cfg.modules_dir)
        for item in cfg.root.items[0].items:  # cada ferramenta aponta para um módulo existente
            module = item.action.partition(":")[0]
            self.assertTrue((cfg.modules_dir / f"{module}.py").is_file(), item.action)

    def test_unsupported_extension_and_syntax_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            yml = Path(tmp, "m.yaml")
            yml.write_text("a: 1", encoding="utf-8")
            self.assertRaises(ConfigError, load, yml)
            bad = Path(tmp, "m.json")
            bad.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ConfigError) as cm:
                load(bad)
            self.assertIn("sintaxe", str(cm.exception))
            self.assertRaises(ConfigError, load, Path(tmp, "missing.toml"))

    def test_json_roundtrip_from_dict(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "m.json")
            data = raw()
            data["appearance"] = {}
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(load(path).app.name, "Test")


if __name__ == "__main__":
    unittest.main()
