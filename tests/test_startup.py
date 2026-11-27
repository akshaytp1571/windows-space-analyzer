"""Tests for startup-entry inventory and reversible enable/disable operations."""

from __future__ import annotations

import os
import tempfile
import unittest
from dataclasses import replace
from unittest import mock

from space_analyzer import startup, system


class _FakeRegistryKey:
    def __init__(self, registry: "_FakeWinreg", hive: int, path: str, view: int) -> None:
        self.registry = registry
        self.hive = hive
        self.path = path
        self.view = view

    def __enter__(self) -> "_FakeRegistryKey":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


class _FakeWinreg:
    HKEY_CURRENT_USER = 1
    HKEY_LOCAL_MACHINE = 2
    KEY_QUERY_VALUE = 0x0001
    KEY_READ = 0x0001
    KEY_SET_VALUE = 0x0002
    KEY_WOW64_64KEY = 0x0100
    KEY_WOW64_32KEY = 0x0200
    REG_SZ = 1
    REG_EXPAND_SZ = 2
    REG_BINARY = 3
    _VIEW_MASK = KEY_WOW64_32KEY | KEY_WOW64_64KEY

    def __init__(self) -> None:
        self.values: dict[tuple[int, str, int], dict[str, tuple[object, int]]] = {}

    def add(
        self, hive: int, path: str, name: str, data: object, kind: int = REG_SZ,
        view: int = KEY_WOW64_64KEY,
    ) -> None:
        self.values.setdefault((hive, path, view), {})[name] = (data, kind)

    def OpenKey(self, hive: int, path: str, _reserved: int, access: int) -> _FakeRegistryKey:
        view = access & self._VIEW_MASK
        if (hive, path, view) not in self.values:
            raise FileNotFoundError(2, "registry key not found")
        return _FakeRegistryKey(self, hive, path, view)

    def CreateKeyEx(self, hive: int, path: str, _reserved: int, access: int) -> _FakeRegistryKey:
        view = access & self._VIEW_MASK
        self.values.setdefault((hive, path, view), {})
        return _FakeRegistryKey(self, hive, path, view)

    def EnumValue(self, key: _FakeRegistryKey, index: int) -> tuple[str, object, int]:
        values = list(key.registry.values[(key.hive, key.path, key.view)].items())
        if index >= len(values):
            raise OSError(259, "no more values")
        name, (data, kind) = values[index]
        return name, data, kind

    def QueryValueEx(self, key: _FakeRegistryKey, name: str) -> tuple[object, int]:
        try:
            return key.registry.values[(key.hive, key.path, key.view)][name]
        except KeyError as exc:
            raise FileNotFoundError(2, "registry value not found") from exc

    def SetValueEx(self, key: _FakeRegistryKey, name: str, _reserved: int, kind: int, data: object) -> None:
        key.registry.values[(key.hive, key.path, key.view)][name] = (data, kind)

    def DeleteValue(self, key: _FakeRegistryKey, name: str) -> None:
        try:
            del key.registry.values[(key.hive, key.path, key.view)][name]
        except KeyError as exc:
            raise FileNotFoundError(2, "registry value not found") from exc


def _run_key(name: str = "Run") -> str:
    return rf"{startup._RUN_BASE}\{name}"


class RegistryStartupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.winreg = _FakeWinreg()
        self.winreg.add(
            self.winreg.HKEY_CURRENT_USER, _run_key(), "Test App",
            r"C:\Apps\test.exe --start", self.winreg.REG_EXPAND_SZ,
            view=0,
        )
        self.patches = (
            mock.patch.object(system, "IS_WINDOWS", True),
            mock.patch.object(startup, "_is_64bit_windows", return_value=True),
            mock.patch.object(startup, "_get_winreg", return_value=self.winreg),
            mock.patch.object(startup, "_startup_folders", return_value=[]),
        )
        for patcher in self.patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_lists_registry_entries_with_source_and_location(self) -> None:
        entries = startup.list_entries()
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual(entry.name, "Test App")
        self.assertEqual(entry.command, r"C:\Apps\test.exe --start")
        self.assertEqual(entry.source, "Registry • Current user • Run (shared)")
        self.assertEqual(entry.location, rf"HKCU\{_run_key()} (shared)")
        self.assertTrue(entry.enabled)
        self.assertFalse(entry.requires_admin)

    def test_lists_32bit_machine_startup_values_on_a_64bit_windows_host(self) -> None:
        self.winreg.add(
            self.winreg.HKEY_LOCAL_MACHINE, _run_key(), "32-bit App",
            r"C:\Apps\legacy.exe", view=self.winreg.KEY_WOW64_32KEY,
        )
        entry = next(item for item in startup.list_entries() if item.name == "32-bit App")
        self.assertEqual(entry.source, "Registry • All users • Run (32-bit)")
        self.assertEqual(entry._registry_view, self.winreg.KEY_WOW64_32KEY)

    def test_current_user_shared_view_is_not_listed_twice(self) -> None:
        self.winreg.add(
            self.winreg.HKEY_CURRENT_USER, _run_key(), "Test App",
            r"C:\Apps\test.exe --start", self.winreg.REG_EXPAND_SZ,
            view=self.winreg.KEY_WOW64_32KEY,
        )
        entries = [entry for entry in startup.list_entries() if entry.name == "Test App"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]._registry_view, 0)

    def test_32bit_machine_view_can_be_disabled_and_restored_independently(self) -> None:
        self.winreg.add(
            self.winreg.HKEY_LOCAL_MACHINE, _run_key(), "64-bit App",
            r"C:\Apps\native.exe", self.winreg.REG_SZ,
            view=self.winreg.KEY_WOW64_64KEY,
        )
        self.winreg.add(
            self.winreg.HKEY_LOCAL_MACHINE, _run_key(), "32-bit App",
            r"C:\Apps\legacy.exe", self.winreg.REG_SZ,
            view=self.winreg.KEY_WOW64_32KEY,
        )
        entry = next(item for item in startup.list_entries() if item.name == "32-bit App")
        with mock.patch.object(system, "is_admin", return_value=True):
            self.assertIsNone(startup.set_enabled(entry, False))
        disabled_key = startup._disabled_registry_key(_run_key())
        x86_id = (
            self.winreg.HKEY_LOCAL_MACHINE, disabled_key, self.winreg.KEY_WOW64_32KEY
        )
        self.assertEqual(self.winreg.values[x86_id]["32-bit App"], (
            r"C:\Apps\legacy.exe", self.winreg.REG_SZ
        ))
        self.assertIn((
            self.winreg.HKEY_LOCAL_MACHINE, _run_key(), self.winreg.KEY_WOW64_64KEY
        ), self.winreg.values)
        self.assertIn("64-bit App", self.winreg.values[(
            self.winreg.HKEY_LOCAL_MACHINE, _run_key(), self.winreg.KEY_WOW64_64KEY
        )])
        disabled_entry = next(
            item for item in startup.list_entries()
            if item.name == "32-bit App" and not item.enabled
        )
        self.assertEqual(disabled_entry._registry_view, self.winreg.KEY_WOW64_32KEY)
        with mock.patch.object(system, "is_admin", return_value=True):
            self.assertIsNone(startup.set_enabled(disabled_entry, True))
        self.assertEqual(self.winreg.values[(
            self.winreg.HKEY_LOCAL_MACHINE, _run_key(), self.winreg.KEY_WOW64_32KEY
        )]["32-bit App"], (r"C:\Apps\legacy.exe", self.winreg.REG_SZ))
        self.assertNotIn("32-bit App", self.winreg.values[x86_id])

    def test_32bit_windows_uses_one_native_view(self) -> None:
        self.winreg.add(
            self.winreg.HKEY_LOCAL_MACHINE, _run_key(), "Native App",
            r"C:\Apps\native.exe", view=0,
        )
        with mock.patch.object(startup, "_is_64bit_windows", return_value=False):
            entries = [entry for entry in startup.list_entries() if entry.name == "Native App"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].source, "Registry • All users • Run (32-bit)")

    def test_disable_and_enable_preserve_registry_data_and_type(self) -> None:
        entry = startup.list_entries()[0]
        self.assertIsNone(startup.set_enabled(entry, False))
        disabled = startup.list_entries()
        self.assertEqual(len(disabled), 1)
        self.assertFalse(disabled[0].enabled)
        disabled_key = startup._disabled_registry_key(_run_key())
        self.assertEqual(
            self.winreg.values[(
                self.winreg.HKEY_CURRENT_USER, disabled_key, 0
            )]["Test App"],
            (r"C:\Apps\test.exe --start", self.winreg.REG_EXPAND_SZ),
        )
        self.assertIsNone(startup.set_enabled(disabled[0], True))
        self.assertEqual(startup.list_entries(), [entry])

    def test_machine_entry_requires_admin_before_mutating_registry(self) -> None:
        machine_key = _run_key("RunOnce")
        self.winreg.add(self.winreg.HKEY_LOCAL_MACHINE, machine_key, "Machine App", "C:\\tool.exe")
        with mock.patch.object(system, "is_admin", return_value=False):
            entry = next(item for item in startup.list_entries() if item.name == "Machine App")
            error = startup.set_enabled(entry, False)
        self.assertTrue(entry.requires_admin)
        self.assertIn("administrator", error or "")
        self.assertIn((
            self.winreg.HKEY_LOCAL_MACHINE, machine_key, self.winreg.KEY_WOW64_64KEY
        ), self.winreg.values)
        self.assertNotIn(
            (
                self.winreg.HKEY_LOCAL_MACHINE,
                startup._disabled_registry_key(machine_key),
                self.winreg.KEY_WOW64_64KEY,
            ),
            self.winreg.values,
        )

    def test_non_string_registry_values_are_not_offered(self) -> None:
        self.winreg.add(self.winreg.HKEY_CURRENT_USER, _run_key(), "Binary", b"data", self.winreg.REG_BINARY, view=0)
        self.assertEqual([entry.name for entry in startup.list_entries()], ["Test App"])

    def test_changed_value_is_not_moved_from_stale_entry(self) -> None:
        entry = startup.list_entries()[0]
        self.winreg.add(self.winreg.HKEY_CURRENT_USER, _run_key(), "Test App", "C:\\new.exe", view=0)
        error = startup.set_enabled(entry, False)
        self.assertIn("changed", error or "")
        self.assertIn("Test App", self.winreg.values[(
            self.winreg.HKEY_CURRENT_USER, _run_key(), 0
        )])

    def test_restore_refuses_a_name_collision_and_keeps_disabled_value(self) -> None:
        entry = startup.list_entries()[0]
        self.assertIsNone(startup.set_enabled(entry, False))
        disabled = startup.list_entries()[0]
        self.winreg.add(self.winreg.HKEY_CURRENT_USER, _run_key(), "Test App", "C:\\other.exe", view=0)
        error = startup.set_enabled(disabled, True)
        self.assertIn("already exists", error or "")
        self.assertIn("Test App", self.winreg.values[(
            self.winreg.HKEY_CURRENT_USER, startup._disabled_registry_key(_run_key()),
            0,
        )])

    def test_registry_hive_is_resolved_from_the_validated_location(self) -> None:
        self.winreg.add(
            self.winreg.HKEY_LOCAL_MACHINE, _run_key(), "Test App",
            r"C:\Machine\test.exe", self.winreg.REG_SZ,
        )
        current_user_entry = next(
            item for item in startup.list_entries() if item._registry_hive_name == "HKCU"
        )
        entry = replace(current_user_entry, _registry_hive=self.winreg.HKEY_LOCAL_MACHINE)

        self.assertIsNone(startup.set_enabled(entry, False))
        current_user_disabled = self.winreg.values[(
            self.winreg.HKEY_CURRENT_USER, startup._disabled_registry_key(_run_key()),
            0,
        )]
        machine_run = self.winreg.values[(
            self.winreg.HKEY_LOCAL_MACHINE, _run_key(), self.winreg.KEY_WOW64_64KEY,
        )]
        self.assertIn("Test App", current_user_disabled)
        self.assertIn("Test App", machine_run)


class StartupFolderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = os.path.join(self.temp.name, "Startup")
        os.mkdir(self.folder)
        self.file_path = os.path.join(self.folder, "Example.lnk")
        with open(self.file_path, "wb") as output:
            output.write(b"shortcut-placeholder")
        self.patchers = (
            mock.patch.object(system, "IS_WINDOWS", True),
            mock.patch.object(startup, "_get_winreg", return_value=_FakeWinreg()),
            mock.patch.object(startup, "_startup_folders", return_value=[{
                "scope": "user", "path": self.folder, "requires_admin": False,
            }]),
        )
        for patcher in self.patchers:
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_disable_and_enable_moves_file_without_removing_contents(self) -> None:
        entry = startup.list_entries()[0]
        self.assertEqual(entry.name, "Example.lnk")
        self.assertIsNone(startup.set_enabled(entry, False))
        disabled = startup.list_entries()
        self.assertEqual(len(disabled), 1)
        self.assertFalse(disabled[0].enabled)
        self.assertEqual(disabled[0].name, "Example.lnk")
        self.assertNotEqual(disabled[0].command, entry.command)
        self.assertIsNone(startup.set_enabled(disabled[0], True))
        self.assertTrue(os.path.isfile(self.file_path))
        with open(self.file_path, "rb") as source:
            self.assertEqual(source.read(), b"shortcut-placeholder")

    def test_restore_refuses_to_overwrite_an_existing_startup_file(self) -> None:
        entry = startup.list_entries()[0]
        self.assertIsNone(startup.set_enabled(entry, False))
        with open(self.file_path, "wb") as output:
            output.write(b"replacement")
        disabled = next(item for item in startup.list_entries() if not item.enabled)
        error = startup.set_enabled(disabled, True)
        self.assertIn("already exists", error or "")
        self.assertTrue(os.path.exists(disabled.command))

    def test_restore_refuses_when_managed_disabled_folder_becomes_a_link(self) -> None:
        entry = startup.list_entries()[0]
        self.assertIsNone(startup.set_enabled(entry, False))
        disabled = next(item for item in startup.list_entries() if not item.enabled)
        disabled_folder = os.path.join(self.folder, startup._DISABLED_FOLDER_NAME)
        original_check = startup._real_directory

        def directory_check(path: str) -> bool:
            if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(disabled_folder)):
                return False
            return original_check(path)

        with mock.patch.object(startup, "_real_directory", side_effect=directory_check):
            error = startup.set_enabled(disabled, True)

        self.assertIn("unavailable or is a link", error or "")
        self.assertTrue(os.path.exists(disabled.command))

    def test_symlinked_files_are_skipped(self) -> None:
        target = os.path.join(self.temp.name, "target.exe")
        with open(target, "wb") as output:
            output.write(b"target")
        link = os.path.join(self.folder, "Linked.lnk")
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are unavailable in this environment")
        self.assertEqual([entry.name for entry in startup.list_entries()], ["Example.lnk"])

    def test_desktop_ini_metadata_is_not_listed_as_a_startup_program(self) -> None:
        with open(os.path.join(self.folder, "desktop.ini"), "wb") as output:
            output.write(b"folder metadata")
        self.assertEqual([entry.name for entry in startup.list_entries()], ["Example.lnk"])


class PlatformBehaviorTests(unittest.TestCase):
    def test_list_is_empty_off_windows_and_mutation_is_explained(self) -> None:
        entry = startup.StartupEntry("App", "app.exe", "source", True, "location")
        with mock.patch.object(system, "IS_WINDOWS", False):
            self.assertEqual(startup.list_entries(), [])
            self.assertIn("Windows", startup.set_enabled(entry, False) or "")


if __name__ == "__main__":
    unittest.main()
