import io
import os
import signal
import sys
import unittest
from unittest import mock

from menu_core import platform
from menu_core.colors import Palette, color_disabled_by_env


def stream(encoding):
    return io.TextIOWrapper(io.BytesIO(), encoding=encoding)


class UnicodeDetectionTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("MENU_ASCII", None)

    def test_by_encoding(self):
        self.assertTrue(platform.supports_unicode(stream("utf-8")))
        self.assertFalse(platform.supports_unicode(stream("ascii")))
        self.assertFalse(platform.supports_unicode(stream("cp1252")))  # sem ┌ nem ⚛

    def test_overrides(self):
        self.assertFalse(platform.supports_unicode(stream("utf-8"), charset="ascii"))
        self.assertTrue(platform.supports_unicode(stream("ascii"), charset="utf8"))
        os.environ["MENU_ASCII"] = "1"
        self.assertFalse(platform.supports_unicode(stream("utf-8"), charset="utf8"))


class TransliterationTests(unittest.TestCase):
    def test_accents_become_ascii_letters(self):
        self.assertEqual("Opção Até ⚛".encode("ascii", "menu_translit"), b"Opcao Ate ?")


class ColorTests(unittest.TestCase):
    def test_no_color_env(self):
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            self.assertTrue(color_disabled_by_env())
        with mock.patch.dict(os.environ, {"NO_COLOR": ""}):
            self.assertFalse(color_disabled_by_env())

    def test_no_color_disables_app_colors(self):
        from .support import config
        from menu_core.menu import MenuApp
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}), mock.patch.object(platform, "is_tty", return_value=True):
            self.assertFalse(MenuApp(config()).palette.enabled)

    def test_non_tty_disables_colors(self):
        from .support import config
        from menu_core.menu import MenuApp
        with mock.patch.dict(os.environ, {"NO_COLOR": ""}), mock.patch.object(platform, "is_tty", return_value=False):
            self.assertFalse(MenuApp(config()).palette.enabled)

    def test_palette(self):
        self.assertEqual(Palette(enabled=False)("primary", "x"), "x")
        self.assertEqual(Palette(enabled=True)("primary", "x"), "\033[1;31mx\033[0m")
        self.assertRaises(ValueError, Palette, {"primary": "pink"})


class PlatformTests(unittest.TestCase):
    def test_os_name(self):
        self.assertIn(platform.os_name(), {"Linux", "Windows", "macOS"} | {sys.platform})

    def test_enable_vt_never_raises(self):
        self.assertIsInstance(platform.enable_windows_vt(), bool)

    def test_terminated_is_not_an_exception_subclass(self):
        # Um "except Exception" em um módulo não pode engolir o SIGTERM.
        self.assertFalse(issubclass(platform.Terminated, Exception))

    @unittest.skipUnless(hasattr(signal, "SIGTERM") and sys.platform != "win32",
                         "no Windows o SIGTERM externo não chama handlers")
    def test_sigterm_handler_raises_terminated(self):
        old = signal.getsignal(signal.SIGTERM)
        self.addCleanup(signal.signal, signal.SIGTERM, old)
        platform.install_signal_handlers()
        with self.assertRaises(platform.Terminated):
            signal.raise_signal(signal.SIGTERM)

    def test_clear_screen_is_noop_off_tty(self):
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            platform.clear_screen()
        self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
