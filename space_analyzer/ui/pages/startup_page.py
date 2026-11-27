"""Startup page: inspect sign-in entries and reversibly disable or restore them."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from space_analyzer import startup as startupmod
from space_analyzer.ui import dialogs, icons, theme
from space_analyzer.ui.state import AppState
from space_analyzer.ui.widgets import EmptyState, PageHeader, PageScroll, Panel, set_role
from space_analyzer.ui.workers import Worker

_STOP_WAIT_MS = 5000
_HEADERS = ("PROGRAM", "SOURCE", "AT SIGN-IN")
_NAME_COLUMN = 0
_SOURCE_COLUMN = 1
_STATE_COLUMN = 2
_IDLE_HINT = "Open Startup or click Refresh list to inspect sign-in programs."
_NO_MATCH = "No startup entry matches that filter."


class StartupPage(QWidget):
    """Show supported startup entries and toggle them for a future sign-in."""

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state = state
        self._worker: Worker | None = None
        self._busy = False
        self._has_loaded = False
        self._reload_after_worker = False
        self._entries: list[startupmod.StartupEntry] = []
        self._shown: list[startupmod.StartupEntry] = []

        self._find = QLineEdit()
        self._find.setPlaceholderText("filter by program, command, or source")
        self._find.setClearButtonEnabled(True)
        self._find.setMinimumWidth(250)

        self._table = self._build_table()
        self._empty = EmptyState(
            _IDLE_HINT,
            "Run and RunOnce registry entries and Startup-folder files are listed.",
            glyph="power",
        )

        self._command = set_role(QLabel("Select a row to inspect its startup command."), "muted")
        self._command.setTextFormat(Qt.TextFormat.PlainText)
        self._command.setWordWrap(True)
        self._command.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._command.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self._scope_note = set_role(
            QLabel("Changes apply at the next sign-in. They do not stop a program that is already running. All-users entries require administrator rights."),
            "muted",
        )
        self._scope_note.setWordWrap(True)

        self._status = set_role(QLabel("IDLE — open this page to list startup entries"), "status")
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setWordWrap(True)
        self._status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self._refresh_button = QPushButton("Refresh list")
        self._refresh_button.setIcon(icons.icon("radar", theme.TEXT_MUTED, 14))
        self._refresh_button.setProperty("ghost", "true")
        self._refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_button.clicked.connect(self._start_listing)

        self._toggle_button = QPushButton("Disable at sign-in")
        self._toggle_button.setIcon(icons.icon("power", theme.WARN, 14))
        self._toggle_button.setProperty("ghost", "true")
        self._toggle_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_button.setEnabled(False)
        self._toggle_button.clicked.connect(self._toggle_selected)

        self._build_layout()
        self._find.textChanged.connect(self._refresh)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        self._state.admin_changed.connect(self._update_buttons)

    def showEvent(self, event: QShowEvent) -> None:
        """Read the inventory the first time the user opens Startup."""
        super().showEvent(event)
        if not self._has_loaded:
            self._has_loaded = True
            self._start_listing()

    def shutdown(self) -> None:
        """Ask a running inventory or toggle operation to stop, then wait briefly."""
        worker = self._worker
        if worker is None or not worker.isRunning():
            return
        worker.cancel()
        worker.wait(_STOP_WAIT_MS)

    def _build_table(self) -> QTableWidget:
        """Create the read-only table for startup entries."""
        table = QTableWidget()
        table.setColumnCount(len(_HEADERS))
        table.setHorizontalHeaderLabels(list(_HEADERS))
        table.setAlternatingRowColors(True)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setShowGrid(False)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(30)
        header = table.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(_NAME_COLUMN, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(_SOURCE_COLUMN, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(_STATE_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        table.setSortingEnabled(False)
        return table

    def _build_layout(self) -> None:
        """Arrange the header, filter, entries, selected command and actions."""
        header = PageHeader(
            "07 / sign-in programs",
            "Startup",
            "See what Windows starts when you sign in. Disable an entry for the next sign-in, "
            "or enable it again later. This does not stop a program that is already running.",
        )

        filters = QHBoxLayout()
        filters.setSpacing(9)
        filters.addWidget(set_role(QLabel("FILTER"), "caption"))
        filters.addWidget(self._find, 1)
        filters.addWidget(self._refresh_button)

        panel = Panel(
            title="Sign-in entries",
            glyph="power",
            caption="select a row to inspect its command",
            margins=(12, 10, 12, 10),
        )
        panel.add(self._empty, 1)
        panel.add(self._table, 1)
        panel.add(self._command)
        panel.add(self._scope_note)

        actions = QHBoxLayout()
        actions.setSpacing(9)
        actions.addWidget(self._status, 1)
        actions.addWidget(self._toggle_button)

        scroll = PageScroll(spacing=12)
        layout = scroll.body()
        layout.addWidget(header)
        layout.addLayout(filters)
        layout.addWidget(panel, 1)
        layout.addLayout(actions)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def _start_listing(self) -> None:
        """Read supported startup locations on a background thread."""
        if self._busy:
            return
        self._busy = True
        self._has_loaded = True
        self._refresh_button.setEnabled(False)
        self._status.setText("LISTING — reading sign-in entries")
        worker = Worker(startupmod.list_entries)
        worker.succeeded.connect(self._on_listed)
        worker.errored.connect(self._on_failed)
        worker.finished.connect(self._on_finished)
        self._worker = worker
        self._update_buttons()
        worker.start()

    def _on_listed(self, found: object) -> None:
        """Store the entries returned by the worker and redraw the page."""
        self._entries = [
            entry for entry in found
            if isinstance(entry, startupmod.StartupEntry)
        ] if isinstance(found, list) else []
        self._refresh()
        if self._entries:
            self._status.setText(f"LISTED — {len(self._entries)} startup entry/entries found")
        elif startupmod.system.IS_WINDOWS:
            self._status.setText("EMPTY — no supported startup entries were found")
        else:
            self._status.setText("UNAVAILABLE — startup controls require Windows")

    def _on_failed(self, message: str) -> None:
        """Show an inventory or operation error without hiding it."""
        self._status.setText(f"FAILED — {message}")

    def _on_finished(self) -> None:
        """Re-enable controls and refresh after a successful toggle."""
        self._busy = False
        self._refresh_button.setEnabled(True)
        self._update_buttons()
        if self._reload_after_worker:
            self._reload_after_worker = False
            self._start_listing()

    def _refresh(self) -> None:
        """Redraw the table from the current filter and stored entries."""
        query = self._find.text().strip().casefold()
        self._shown = [entry for entry in self._entries if self._matches(entry, query)]
        self._table.setRowCount(0)
        self._table.setRowCount(len(self._shown))
        for row, entry in enumerate(self._shown):
            name = QTableWidgetItem(entry.name)
            name.setData(Qt.ItemDataRole.UserRole, entry.name)
            self._table.setItem(row, _NAME_COLUMN, name)

            source = QTableWidgetItem(entry.source)
            source.setForeground(QBrush(QColor(theme.TEXT_MUTED)))
            self._table.setItem(row, _SOURCE_COLUMN, source)

            state_text = "ENABLED" if entry.enabled else "DISABLED"
            state_item = QTableWidgetItem(state_text)
            state_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            state_item.setForeground(QBrush(QColor(theme.SIGNAL if entry.enabled else theme.WARN)))
            self._table.setItem(row, _STATE_COLUMN, state_item)

        has_rows = bool(self._shown)
        self._table.setVisible(has_rows)
        self._empty.setVisible(not has_rows)
        if not self._entries:
            self._empty.set_text(
                _IDLE_HINT if not self._has_loaded else "No supported startup entries were found.",
                "Only Run/RunOnce registry entries and regular files in Startup folders are included.",
            )
        elif not has_rows:
            self._empty.set_text(_NO_MATCH, "Clear the filter to see all startup entries.")
        self._on_selection_changed()

    @staticmethod
    def _matches(entry: startupmod.StartupEntry, query: str) -> bool:
        """True when the entry matches by name, command or source."""
        if not query:
            return True
        return any(query in value.casefold() for value in (entry.name, entry.command, entry.source))

    def _on_selection_changed(self) -> None:
        """Show details for the selected item and refresh the toggle button."""
        entry = self._selected_entry()
        self._command.setText(
            f"{entry.location}\n{entry.command}" if entry is not None
            else "Select a row to inspect its startup command."
        )
        self._update_buttons()

    def _selected_entry(self) -> startupmod.StartupEntry | None:
        """Return the startup entry represented by the selected row."""
        selection = self._table.selectionModel()
        rows = selection.selectedRows() if selection is not None else []
        if not rows:
            return None
        row = rows[0].row()
        return self._shown[row] if 0 <= row < len(self._shown) else None

    def _update_buttons(self) -> None:
        """Enable the reversible change only for an actionable selected entry."""
        entry = self._selected_entry()
        if entry is None:
            self._toggle_button.setEnabled(False)
            self._toggle_button.setText("Disable at sign-in")
            return
        if entry.enabled:
            self._toggle_button.setText("Disable at sign-in")
            self._toggle_button.setIcon(icons.icon("power", theme.WARN, 14))
        else:
            self._toggle_button.setText("Enable at sign-in")
            self._toggle_button.setIcon(icons.icon("check", theme.SIGNAL, 14))
        allowed = not entry.requires_admin or self._state.admin
        self._toggle_button.setEnabled(not self._busy and allowed)
        if entry.requires_admin and not self._state.admin:
            self._status.setText("REQUIRES ADMIN — restart as administrator to change this all-users entry")
        elif self._status.text().startswith("REQUIRES ADMIN —"):
            self._status.setText(f"LISTED — {len(self._entries)} startup entry/entries found")

    def _toggle_selected(self) -> None:
        """Ask before changing an entry, then perform the reversible change in a worker."""
        entry = self._selected_entry()
        if entry is None or self._busy:
            return
        enabled = not entry.enabled
        action = "Enable" if enabled else "Disable"
        text = (
            f"{action} {entry.name} at sign-in?\n\n"
            "This changes whether Windows starts it at the next sign-in. It does not "
            "stop a program that is already running. The original startup entry is preserved "
            "so you can restore it later."
        )
        details = [f"Source: {entry.source}", f"Location: {entry.location}", f"Command: {entry.command}"]
        if not dialogs.confirm(self, f"{action} at sign-in?", text, details):
            return

        self._busy = True
        self._refresh_button.setEnabled(False)
        self._toggle_button.setEnabled(False)
        verb = "enabling" if enabled else "disabling"
        self._status.setText(f"CHANGING — {verb} {entry.name}")
        worker = Worker(startupmod.set_enabled, entry, enabled)
        worker.succeeded.connect(lambda result: self._on_changed(result, entry, enabled))
        worker.errored.connect(self._on_failed)
        worker.finished.connect(self._on_finished)
        self._worker = worker
        worker.start()

    def _on_changed(self, result: object, entry: startupmod.StartupEntry, enabled: bool) -> None:
        """Report a rejected change or request an updated inventory after success."""
        if result is not None:
            self._status.setText(f"FAILED — {result}")
            return
        state = "ENABLED" if enabled else "DISABLED"
        self._status.setText(f"{state} — change applies at the next sign-in")
        self._reload_after_worker = True

