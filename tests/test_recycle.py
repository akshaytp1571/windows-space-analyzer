"""Tests for Recycle Bin sending and its best-effort failure diagnostics."""

from __future__ import annotations

import tempfile
import unittest
from unittest import mock

from space_analyzer import recycle


class RecycleFailureDiagnosticsTests(unittest.TestCase):
    """Keep the original move error while adding optional lock information."""

    def test_sharing_error_includes_possible_users_and_retry_advice(self) -> None:
        error = OSError("sharing violation")
        error.winerror = 32
        failures = []
        with tempfile.NamedTemporaryFile() as handle, mock.patch.object(
            recycle.locks, "processes_using", return_value=["Editor (PID 42)"]
        ) as diagnose:
            recycle._retry_one_by_one(
                [handle.name], lambda _paths: (_ for _ in ()).throw(error), [], failures
            )
        diagnose.assert_called_once_with(handle.name)
        self.assertEqual(len(failures), 1)
        self.assertEqual(
            failures[0].reason.split(" Restart Manager lists", 1)[0],
            recycle._reason(error),
        )
        self.assertIn("possible users: Editor (PID 42)", failures[0].reason)
        self.assertIn("Close the program using it and try again", failures[0].reason)

    def test_non_lock_error_does_not_query_restart_manager(self) -> None:
        error = PermissionError("access denied")
        error.winerror = 5
        failures = []
        with tempfile.NamedTemporaryFile() as handle, mock.patch.object(
            recycle.locks, "processes_using"
        ) as diagnose:
            recycle._retry_one_by_one(
                [handle.name], lambda _paths: (_ for _ in ()).throw(error), [], failures
            )
        diagnose.assert_not_called()
        self.assertEqual(failures[0].reason, "access denied")

    def test_diagnostic_failure_preserves_original_error(self) -> None:
        error = OSError("sharing violation")
        error.winerror = 33
        failures = []
        with tempfile.NamedTemporaryFile() as handle, mock.patch.object(
            recycle.locks, "processes_using", side_effect=RuntimeError("API failed")
        ):
            recycle._retry_one_by_one(
                [handle.name], lambda _paths: (_ for _ in ()).throw(error), [], failures
            )
        self.assertEqual(failures[0].reason, recycle._reason(error))

    def test_restart_manager_is_used_for_the_fileoperation_sharing_hresult(self) -> None:
        error = OSError("IFileOperation failed with 0x80270028")
        error.winerror = 0x80270028
        with mock.patch.object(
            recycle.locks, "processes_using", return_value=["Explorer (PID 42)"]
        ) as diagnose:
            reason = recycle._failure_reason("file.dat", error)
        diagnose.assert_called_once_with("file.dat")
        self.assertIn("in use", reason)
        self.assertIn("Explorer (PID 42)", reason)

    def test_diagnostic_is_limited_to_eight_processes(self) -> None:
        error = OSError("sharing violation")
        error.winerror = 32
        names = [f"App {number}" for number in range(10)]
        with mock.patch.object(recycle.locks, "processes_using", return_value=names):
            reason = recycle._failure_reason("file.dat", error)
        self.assertIn("App 7", reason)
        self.assertNotIn("App 8", reason)
        self.assertIn("and 2 more", reason)


if __name__ == "__main__":
    unittest.main()
