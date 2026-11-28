import unittest
from unittest import mock

from menu_core import sysinfo
from menu_core.config import ConfigError

from .support import config, raw


class CollectTests(unittest.TestCase):
    def test_real_machine_returns_labelled_strings(self):
        rows = sysinfo.collect()
        labels = [k for k, _ in rows]
        self.assertIn("OS", labels)
        self.assertIn("Date and Hour", labels)
        self.assertTrue(all(isinstance(v, str) and v for _, v in rows))

    def test_order_follows_fields_and_host_override(self):
        rows = sysinfo.collect(("host", "kernel"), host="Gabriel Strider")
        self.assertEqual(rows[0], ("Host", "Gabriel Strider"))
        self.assertEqual(rows[1][0], "Kernel")

    def test_failing_field_is_skipped(self):
        with mock.patch.object(sysinfo, "memory", side_effect=OSError("sem permissão")):
            rows = sysinfo.collect(("memory", "datetime"))
        self.assertEqual([k for k, _ in rows], ["Date and Hour"])

    def test_empty_value_is_skipped(self):
        with mock.patch.object(sysinfo, "shell", return_value=""):
            self.assertEqual(sysinfo.collect(("shell",)), [])

    def test_disk_labels_are_numbered(self):
        usage = mock.Mock(used=1 << 30, total=4 << 30)
        with mock.patch.object(sysinfo.shutil, "disk_usage", return_value=usage):
            with mock.patch.object(sysinfo, "IS_WINDOWS", False), mock.patch.object(sysinfo, "IS_MAC", True),                  mock.patch.object(sysinfo.Path, "glob", return_value=[]):
                self.assertEqual(sysinfo.disks(), [("Disk (/)", "1.0GiB / 4.0GiB (25%)")])

    def test_size_format(self):
        self.assertEqual(sysinfo._size(3625 * 1024 * 1024), "3.5GiB")
        self.assertEqual(sysinfo._size(512 * 1024 * 1024), "512MiB")


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        cfg = config()
        self.assertTrue(cfg.system.enabled)
        self.assertEqual(cfg.system.fields, sysinfo.FIELDS)

    def test_custom_fields_and_host(self):
        cfg = config(raw(system={"host": "PC", "fields": ["os", "ip"]}))
        self.assertEqual(cfg.system.host, "PC")
        self.assertEqual(cfg.system.fields, ("os", "ip"))

    def test_invalid_field(self):
        with self.assertRaises(ConfigError) as ctx:
            config(raw(system={"fields": ["os", "battery"]}))
        self.assertIn("system.fields", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
