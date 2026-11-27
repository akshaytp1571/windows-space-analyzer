"""Read and toggle programs configured to run when a Windows user signs in.

Disabling an entry preserves it in an app-owned registry key or startup-folder
subfolder. It does not stop a process that is already running or remove its files.
"""

from __future__ import annotations

import os
import re
import stat
import struct
import uuid
from dataclasses import dataclass, field
from typing import Any

from space_analyzer import system

_RUN_BASE = r"SOFTWARE\Microsoft\Windows\CurrentVersion"
_DISABLED_REGISTRY_BASE = r"SOFTWARE\WindowsSpaceAnalyzer\DisabledStartup"
_DISABLED_FOLDER_NAME = "WindowsSpaceAnalyzer Disabled"
_DISABLED_FILE_PREFIX = ".wsa-disabled-"
_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_VIEWS = (("64-bit", "KEY_WOW64_64KEY"), ("32-bit", "KEY_WOW64_32KEY"))
_RUN_NAMES = ("Run", "RunOnce")


@dataclass(frozen=True)
class StartupEntry:
    """One enabled or disabled startup entry and the location needed to restore it.

    `source` and `location` are display strings. Registry and folder metadata are
    retained so set_enabled() can act on the exact entry without parsing UI text.
    """

    name: str
    command: str
    source: str
    enabled: bool
    location: str
    requires_admin: bool = False
    _registry_hive: Any = field(default=None, repr=False, compare=False)
    _registry_hive_name: str | None = field(default=None, repr=False, compare=False)
    _registry_key: str | None = field(default=None, repr=False, compare=False)
    _registry_view: int = field(default=0, repr=False, compare=False)
    _registry_type: int | None = field(default=None, repr=False, compare=False)
    _registry_data: Any = field(default=None, repr=False, compare=False)
    _folder_path: str | None = field(default=None, repr=False, compare=False)
    _folder_directory: str | None = field(default=None, repr=False, compare=False)
    _folder_scope: str | None = field(default=None, repr=False, compare=False)
    _folder_original_name: str | None = field(default=None, repr=False, compare=False)


def list_entries() -> list[StartupEntry]:
    """Return Run/RunOnce registry values and startup-folder files.

    Windows registry access is loaded lazily. On other platforms the function
    returns an empty list, allowing the engine and its tests to import everywhere.
    """
    if not system.IS_WINDOWS:
        return []
    try:
        winreg = _get_winreg()
    except ImportError:
        return []

    entries: list[StartupEntry] = []
    for hive_name, hive, key_path, machine, view_name, view in _registry_sources(winreg):
        access = _access(winreg, view, write=False)
        scope_name = "All users" if machine else "Current user"
        key_name = key_path.rsplit(chr(92), 1)[-1]
        source = f"Registry • {scope_name} • {key_name} ({view_name})"
        location = f"{hive_name}\\{key_path} ({view_name})"
        for name, data, kind in _read_registry_values(winreg, hive, key_path, access):
            if not name or not isinstance(data, str) or kind not in _string_types(winreg):
                continue
            entries.append(StartupEntry(
                name=name, command=data, source=source, enabled=True, location=location,
                requires_admin=machine, _registry_hive=hive,
                _registry_hive_name=hive_name, _registry_key=key_path,
                _registry_view=view, _registry_type=kind, _registry_data=data,
            ))

        disabled_key = _disabled_registry_key(key_path)
        for name, data, kind in _read_registry_values(
            winreg, hive, disabled_key, access
        ):
            if not name or not isinstance(data, str) or kind not in _string_types(winreg):
                continue
            entries.append(StartupEntry(
                name=name, command=data, source=source, enabled=False, location=location,
                requires_admin=machine, _registry_hive=hive,
                _registry_hive_name=hive_name, _registry_key=key_path,
                _registry_view=view, _registry_type=kind, _registry_data=data,
            ))

    for folder in _startup_folders():
        entries.extend(_folder_entries(folder))

    return sorted(entries, key=lambda item: (item.name.casefold(), not item.enabled, item.source.casefold()))


def set_enabled(entry: StartupEntry, enabled: bool) -> str | None:
    """Enable or disable an entry for the next sign-in; return an error if refused.

    Machine-wide entries require administrator rights. A successful change preserves
    the registry value or moves the startup file into an app-owned disabled location.
    It never launches, deletes, or edits the target application.
    """
    if not system.IS_WINDOWS:
        return "Startup settings can only be changed on Windows."
    if entry.enabled == enabled:
        return None
    if entry.requires_admin and not system.is_admin():
        return "Restart Windows Space Analyzer as administrator to change this all-users startup entry."
    if entry._registry_key is not None:
        return _set_registry_enabled(entry, enabled)
    if entry._folder_path is not None:
        return _set_folder_enabled(entry, enabled)
    return "This startup entry has no supported location. Refresh the list and try again."


def _get_winreg() -> Any:
    """Import winreg only on demand."""
    import winreg  # Windows-only: not runnable in this sandbox

    return winreg


def _registry_sources(winreg: Any) -> list[tuple[str, Any, str, bool, str, int]]:
    """Describe Run/RunOnce locations, listing shared HKCU only once."""
    result = []
    hives = (
        ("HKCU", getattr(winreg, "HKEY_CURRENT_USER", None), False),
        ("HKLM", getattr(winreg, "HKEY_LOCAL_MACHINE", None), True),
    )
    views = _VIEWS if _is_64bit_windows() else (("32-bit", None),)
    for hive_name, hive, machine in hives:
        if hive is None:
            continue
        # HKCU\Software is shared by 32-bit and 64-bit processes. Reading it
        # with both WOW64 flags returns the same entries twice; only HKLM has
        # separate redirected views for these Run locations.
        hive_views = views if machine else (("shared", None),)
        for view_name, view_constant in hive_views:
            view = getattr(winreg, view_constant, 0) if view_constant else 0
            for run_name in _RUN_NAMES:
                result.append((
                    hive_name, hive, f"{_RUN_BASE}\\{run_name}", machine, view_name, view
                ))
    return result


def _is_64bit_windows() -> bool:
    """Detect 64-bit Windows even when this process is a 32-bit Python build."""
    if not system.IS_WINDOWS:
        return False
    architecture = (
        os.environ.get("PROCESSOR_ARCHITEW6432")
        or os.environ.get("PROCESSOR_ARCHITECTURE")
        or ""
    ).casefold()
    if architecture:
        return architecture in {"amd64", "ia64", "arm64", "aarch64"}
    return struct.calcsize("P") == 8


def _access(winreg: Any, view: int, *, write: bool) -> int:
    """Build registry access flags for one 32- or 64-bit view."""
    access = getattr(winreg, "KEY_QUERY_VALUE", getattr(winreg, "KEY_READ", 0))
    if write:
        access |= getattr(winreg, "KEY_SET_VALUE", 0)
    else:
        access |= getattr(winreg, "KEY_READ", 0)
    return access | view


def _string_types(winreg: Any) -> set[int]:
    """Registry types that Windows interprets as startup command strings."""
    return {getattr(winreg, "REG_SZ", 1), getattr(winreg, "REG_EXPAND_SZ", 2)}


def _disabled_registry_key(source_key: str) -> str:
    """Mirror a source key below the app-owned disabled-startup registry root."""
    return f"{_DISABLED_REGISTRY_BASE}\\{source_key}"


def _read_registry_values(
    winreg: Any, hive: Any, key_path: str, access: int
) -> list[tuple[str, Any, int]]:
    """Read string values from a registry key; a missing or inaccessible key is empty."""
    try:
        key = winreg.OpenKey(hive, key_path, 0, access)
    except OSError:
        return []
    values: list[tuple[str, Any, int]] = []
    with key:
        index = 0
        while True:
            try:
                values.append(winreg.EnumValue(key, index))
            except OSError:
                break
            index += 1
    return values


def _set_registry_enabled(entry: StartupEntry, enabled: bool) -> str | None:
    """Move one value between its source Run key and matching disabled key."""
    try:
        winreg = _get_winreg()
    except ImportError:
        return "The Windows registry is unavailable."
    hive_name = entry._registry_hive_name
    key_path = entry._registry_key
    if hive_name not in {"HKCU", "HKLM"} or not key_path:
        return "This registry startup location is unsupported. Refresh the list and try again."
    if hive_name == "HKLM" and not system.is_admin():
        return "Restart Windows Space Analyzer as administrator to change this all-users startup entry."
    known = any(
        item[0] == hive_name and item[2] == key_path and item[5] == entry._registry_view
        for item in _registry_sources(winreg)
    )
    if not known:
        return "This registry startup location is unsupported. Refresh the list and try again."
    hive_name = entry._registry_hive_name
    hive = getattr(
        winreg,
        "HKEY_CURRENT_USER" if hive_name == "HKCU" else "HKEY_LOCAL_MACHINE",
        None,
    )
    if hive is None:
        return "The Windows registry hive is unavailable."

    disabled_key = _disabled_registry_key(key_path)
    original_key = disabled_key if enabled else key_path
    destination_key = key_path if enabled else disabled_key
    access = _access(winreg, entry._registry_view, write=True)
    try:
        with winreg.OpenKey(hive, original_key, 0, access) as source:
            data, kind = winreg.QueryValueEx(source, entry.name)
    except OSError as exc:
        return _registry_error(exc)
    if not isinstance(data, str) or kind not in _string_types(winreg):
        return "The startup value is no longer a supported string. Refresh the list."
    if entry._registry_type is not None and (
        kind != entry._registry_type or data != entry._registry_data
    ):
        return "The startup value changed after the list was loaded. Refresh the list and try again."

    try:
        with winreg.OpenKey(hive, destination_key, 0, access) as destination:
            try:
                winreg.QueryValueEx(destination, entry.name)
            except FileNotFoundError:
                pass
            except OSError as exc:
                # Windows reports ERROR_FILE_NOT_FOUND as FileNotFoundError; other
                # registry errors must not be mistaken for an available value name.
                if getattr(exc, "winerror", None) != 2:
                    return _registry_error(exc)
            else:
                return "A startup value with this name already exists at the destination."
    except FileNotFoundError:
        pass
    except OSError as exc:
        if getattr(exc, "winerror", None) != 2:
            return _registry_error(exc)

    try:
        with winreg.CreateKeyEx(hive, destination_key, 0, access) as destination:
            winreg.SetValueEx(destination, entry.name, 0, kind, data)
        with winreg.OpenKey(hive, original_key, 0, access) as source:
            winreg.DeleteValue(source, entry.name)
    except OSError as exc:
        # If writing succeeded but removing the source failed (or vice versa),
        # restore the original state where possible instead of leaving two copies.
        try:
            with winreg.OpenKey(hive, destination_key, 0, access) as destination:
                winreg.DeleteValue(destination, entry.name)
        except OSError:
            pass
        return _registry_error(exc)
    return None


def _registry_error(exc: OSError) -> str:
    """Turn a registry operation failure into a concise UI message."""
    if getattr(exc, "winerror", None) == 5:
        return (
            "Windows denied access to this startup setting. Run as administrator "
            "if it is an all-users entry."
        )
    return f"Could not change the startup setting: {exc}"


def _startup_folders() -> list[dict[str, Any]]:
    """Return the current-user and all-users Startup folders when configured."""
    result: list[dict[str, Any]] = []
    user_root = os.environ.get("APPDATA")
    machine_root = os.environ.get("ProgramData") or os.environ.get("PROGRAMDATA")
    for scope, root, machine in (("user", user_root, False), ("machine", machine_root, True)):
        if not root:
            continue
        folder = os.path.join(root, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
        if any(_same_path(folder, item["path"]) for item in result):
            continue
        result.append({"scope": scope, "path": folder, "requires_admin": machine})
    return result


def _folder_entries(folder: dict[str, Any]) -> list[StartupEntry]:
    """List immediate regular files in a Startup folder and its disabled subfolder."""
    directory = os.path.abspath(str(folder["path"]))
    scope = str(folder["scope"])
    machine = bool(folder["requires_admin"])
    if not _real_directory(directory):
        return []
    source = f"Startup folder • {'All users' if machine else 'Current user'}"
    location = directory
    entries: list[StartupEntry] = []
    try:
        with os.scandir(directory) as children:
            for child in children:
                if child.name.casefold() == "desktop.ini":
                    continue
                if not _regular_file(child.path):
                    continue
                entries.append(StartupEntry(
                    name=child.name, command=child.path, source=source, enabled=True,
                    location=location, requires_admin=machine, _folder_path=child.path,
                    _folder_directory=directory, _folder_scope=scope,
                    _folder_original_name=child.name,
                ))
    except OSError:
        return entries

    disabled_dir = os.path.join(directory, _DISABLED_FOLDER_NAME)
    if not _real_directory(disabled_dir):
        return entries
    try:
        with os.scandir(disabled_dir) as children:
            for child in children:
                original = _decode_disabled_filename(child.name)
                if original is None or not _regular_file(child.path):
                    continue
                entries.append(StartupEntry(
                    name=original, command=child.path, source=source, enabled=False,
                    location=location, requires_admin=machine, _folder_path=child.path,
                    _folder_directory=directory, _folder_scope=scope,
                    _folder_original_name=original,
                ))
    except OSError:
        pass
    return entries


def _set_folder_enabled(entry: StartupEntry, enabled: bool) -> str | None:
    """Move a regular startup file into or out of the app-owned disabled subfolder."""
    folders = _startup_folders()
    folder = next((item for item in folders if item["scope"] == entry._folder_scope), None)
    if folder is None or not _same_path(str(folder["path"]), entry._folder_directory or ""):
        return "The Startup folder changed. Refresh the list and try again."
    if folder["requires_admin"] and not system.is_admin():
        return "Restart Windows Space Analyzer as administrator to change this all-users startup entry."
    directory = os.path.abspath(str(folder["path"]))
    if not _real_directory(directory):
        return "The Startup folder is unavailable or is a link."
    if not entry._folder_path or not entry._folder_original_name:
        return "This Startup folder entry is incomplete. Refresh the list and try again."
    if os.path.basename(entry._folder_original_name) != entry._folder_original_name:
        return "The original Startup filename is invalid. Refresh the list and try again."

    disabled_dir = os.path.join(directory, _DISABLED_FOLDER_NAME)
    if enabled:
        source = entry._folder_path
        destination = os.path.join(directory, entry._folder_original_name)
        if not _same_path(os.path.dirname(os.path.abspath(source)), disabled_dir):
            return "The disabled Startup entry is outside its managed folder."
        if not _real_directory(disabled_dir):
            return "The disabled Startup folder is unavailable or is a link."
    else:
        source = entry._folder_path
        if not _same_path(os.path.dirname(os.path.abspath(source)), directory):
            return "The Startup entry is outside its Startup folder."
        if not _real_directory(disabled_dir):
            try:
                os.mkdir(disabled_dir)
            except FileExistsError:
                pass
            except OSError as exc:
                return f"Could not create the disabled Startup folder: {exc}"
        if not _real_directory(disabled_dir):
            return "The disabled Startup folder is unavailable or is a link."
        stored_name = f"{_DISABLED_FILE_PREFIX}{uuid.uuid4().hex}--{entry._folder_original_name}"
        destination = os.path.join(disabled_dir, stored_name)

    if not _regular_file(source):
        return "The Startup file is missing, is a link, or is no longer a regular file. Refresh the list."
    if os.path.lexists(destination):
        return "A file already exists at the restore location. Move it first, then refresh the list."
    try:
        os.rename(source, destination)
    except OSError as exc:
        return f"Could not move the Startup entry: {exc}"
    return None


def _decode_disabled_filename(name: str) -> str | None:
    """Return the preserved original filename for a file disabled by this app."""
    match = re.match(r"^\.wsa-disabled-[0-9a-f]{32}--(.+)$", name, re.IGNORECASE)
    return match.group(1) if match else None


def _real_directory(path: str) -> bool:
    """True for a real directory, refusing symlinks and Windows reparse points."""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISDIR(info.st_mode) and not _is_reparse(info)


def _regular_file(path: str) -> bool:
    """True for a regular file that is not a symlink or reparse point."""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and not _is_reparse(info)


def _is_reparse(info: os.stat_result) -> bool:
    """Recognize links and Windows reparse points from lstat metadata."""
    attributes = getattr(info, "st_file_attributes", 0)
    return stat.S_ISLNK(info.st_mode) or bool(attributes & _FILE_ATTRIBUTE_REPARSE_POINT)


def _same_path(first: str, second: str) -> bool:
    """Compare normalized absolute paths using the host's case rules."""
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(os.path.abspath(second))
