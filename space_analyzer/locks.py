"""Best-effort Windows Restart Manager diagnostics for files in use."""

from __future__ import annotations

from space_analyzer import system

_ERROR_MORE_DATA = 234
_MAX_ATTEMPTS = 3
_MAX_RESULTS = 64


def processes_using(path: str) -> list[str]:
    """Return possible process users reported by Restart Manager for one path.

    This is diagnostic only: a process reported for a resource is not guaranteed to
    be the cause of a failed move. All API failures return an empty list.
    """
    if not system.IS_WINDOWS or not path:
        return []
    try:
        import ctypes
        from ctypes import wintypes

        class RM_UNIQUE_PROCESS(ctypes.Structure):
            _fields_ = [
                ("dwProcessId", wintypes.DWORD),
                ("ProcessStartTime", wintypes.FILETIME),
            ]

        class RM_PROCESS_INFO(ctypes.Structure):
            _fields_ = [
                ("Process", RM_UNIQUE_PROCESS),
                ("strAppName", wintypes.WCHAR * 256),
                ("strServiceShortName", wintypes.WCHAR * 64),
                ("ApplicationType", ctypes.c_int),
                ("AppStatus", wintypes.ULONG),
                ("TSSessionId", wintypes.DWORD),
                ("bRestartable", wintypes.BOOL),
            ]

        library = ctypes.WinDLL("Rstrtmgr", use_last_error=True)
        start = library.RmStartSession
        start.argtypes = [
            ctypes.POINTER(wintypes.DWORD), wintypes.DWORD, wintypes.LPWSTR
        ]
        start.restype = wintypes.DWORD
        register = library.RmRegisterResources
        register.argtypes = [
            wintypes.DWORD, wintypes.UINT, ctypes.POINTER(wintypes.LPCWSTR),
            wintypes.UINT, ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p,
        ]
        register.restype = wintypes.DWORD
        get_list = library.RmGetList
        get_list.argtypes = [
            wintypes.DWORD, ctypes.POINTER(wintypes.UINT),
            ctypes.POINTER(wintypes.UINT), ctypes.POINTER(RM_PROCESS_INFO),
            ctypes.POINTER(wintypes.DWORD),
        ]
        get_list.restype = wintypes.DWORD
        end = library.RmEndSession
        end.argtypes = [wintypes.DWORD]
        end.restype = wintypes.DWORD

        session = wintypes.DWORD()
        session_key = ctypes.create_unicode_buffer(33)
        if start(ctypes.byref(session), 0, session_key) != 0:
            return []
        try:
            resources = (wintypes.LPCWSTR * 1)(path)
            if register(session, 1, resources, 0, None, 0, None) != 0:
                return []
            needed = wintypes.UINT()
            count = wintypes.UINT()
            reboot_reasons = wintypes.DWORD()
            for _attempt in range(_MAX_ATTEMPTS):
                result = get_list(
                    session, ctypes.byref(needed), ctypes.byref(count), None,
                    ctypes.byref(reboot_reasons),
                )
                if result not in (0, _ERROR_MORE_DATA):
                    return []
                amount = min(int(needed.value), _MAX_RESULTS)
                if amount == 0:
                    return []
                records = (RM_PROCESS_INFO * amount)()
                count = wintypes.UINT(amount)
                result = get_list(
                    session, ctypes.byref(needed), ctypes.byref(count), records,
                    ctypes.byref(reboot_reasons),
                )
                if result == _ERROR_MORE_DATA:
                    continue
                if result != 0:
                    return []
                found: list[str] = []
                for record in records[: min(int(count.value), amount)]:
                    app = record.strAppName.strip()
                    service = record.strServiceShortName.strip()
                    label = app or service
                    if not label:
                        continue
                    if service and app and service.casefold() not in app.casefold():
                        label = f"{app} ({service})"
                    entry = f"{label} (PID {record.Process.dwProcessId})"
                    if entry not in found:
                        found.append(entry)
                return found
            return []
        finally:
            end(session)
    except Exception:
        return []
