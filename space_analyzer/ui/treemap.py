"""Interactive painted folder treemap used by the Overview page."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from space_analyzer import util
from space_analyzer.models import ScanNode
from space_analyzer.ui import theme
from space_analyzer.ui.treemap_layout import (
    Rect,
    TreemapEntry,
    TreemapPlacement,
    entries_for_node,
    squarify,
)


class TreemapWidget(QWidget):
    """Paint immediate folder sizes as tiles and provide selection/drill signals."""

    selection_changed = Signal(object)
    activated = Signal(object)
    back_requested = Signal()

    _GUTTER = 3.0
    _INSET = 4.0
    _FOLDER_COLORS = ("#344c36", "#3b5140", "#344853", "#3e4b55", "#3b4c47", "#414c3d")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._entries: list[TreemapEntry] = []
        self._placements: list[TreemapPlacement] = []
        self._selected: TreemapEntry | None = None
        self._hovered: TreemapEntry | None = None
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Folder size treemap")
        self.setToolTip(
            "Scanned folder sizes. Select a folder, then double-click or press Enter to browse."
        )

    @property
    def selected_entry(self) -> TreemapEntry | None:
        """Return the selected tile, if any."""
        return self._selected

    @property
    def placements(self) -> list[TreemapPlacement]:
        """Return the latest geometry, primarily for UI tests and hit testing."""
        return list(self._placements)

    def set_node(self, node: ScanNode | None) -> None:
        """Show a folder's immediate scanned children and any unlisted residual."""
        self._entries = entries_for_node(node) if node is not None else []
        self._selected = None
        self._hovered = None
        self._rebuild_layout()
        self.selection_changed.emit(None)
        self.update()

    def _rebuild_layout(self) -> None:
        width = max(0.0, self.width() - 2 * self._INSET)
        height = max(0.0, self.height() - 2 * self._INSET)
        self._placements = [
            TreemapPlacement(
                placement.entry,
                Rect(
                    placement.rect.x + self._INSET,
                    placement.rect.y + self._INSET,
                    placement.rect.width,
                    placement.rect.height,
                ),
            )
            for placement in squarify(self._entries, width, height)
        ]

    def _entry_at(self, point: QPoint) -> TreemapEntry | None:
        x, y = float(point.x()), float(point.y())
        for placement in reversed(self._placements):
            rect = placement.rect
            if rect.x <= x < rect.x + rect.width and rect.y <= y < rect.y + rect.height:
                return placement.entry
        return None

    def _tooltip(self, entry: TreemapEntry | None) -> str:
        if entry is None:
            return "Scanned data only. Unreadable and system areas are shown separately above."
        size = util.format_bytes(entry.size)
        if entry.kind == "folder" and entry.node is not None:
            return (
                f"{entry.name}  ·  {size}  ·  "
                f"{util.format_count(entry.node.file_count)} files  ·  "
                f"{util.format_count(entry.node.dir_count)} folders\n"
                f"{entry.path}\nDouble-click or press Enter to browse."
            )
        if entry.kind == "summary":
            return "\n".join(
                (
                    f"{entry.name}  ·  {size}",
                    "Grouped folders are summarized by the scan and cannot be opened here.",
                )
            )
        return "\n".join(
            (
                f"Direct and deeper content  ·  {size}",
                "Files and folders below the scan detail limit are grouped together.",
            )
        )

    def _color(self, entry: TreemapEntry, index: int) -> QColor:
        if entry.kind == "summary":
            return QColor("#30343a")
        if entry.kind == "residual":
            color = QColor(theme.WARN)
            color.setAlpha(95)
            return color
        key = entry.path or entry.name
        palette_index = sum((position + 1) * ord(char) for position, char in enumerate(key))
        return QColor(self._FOLDER_COLORS[(palette_index + index) % len(self._FOLDER_COLORS)])

    def paintEvent(self, event: object) -> None:
        self._rebuild_layout()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(theme.BG_SUNKEN))

        name_font = QFont(self.font())
        name_font.setPointSizeF(9.0)
        name_font.setWeight(QFont.Weight.DemiBold)
        size_font = theme.mono_font(8.0, bold=True)
        for index, placement in enumerate(self._placements):
            rect = placement.rect
            tile = QRectF(
                rect.x + self._GUTTER / 2,
                rect.y + self._GUTTER / 2,
                max(0.0, rect.width - self._GUTTER),
                max(0.0, rect.height - self._GUTTER),
            )
            if tile.width() <= 0 or tile.height() <= 0:
                continue
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._color(placement.entry, index))
            painter.drawRect(tile)

            if placement.entry == self._selected:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(theme.SIGNAL), 2))
                painter.drawRect(tile.adjusted(1, 1, -1, -1))

            if tile.width() < 68 or tile.height() < 31:
                continue
            painter.save()
            painter.setClipRect(tile.adjusted(6, 4, -5, -3))
            name = placement.entry.name
            if placement.entry.kind == "residual":
                name = "Direct and deeper content"
            painter.setFont(name_font)
            painter.setPen(QColor(theme.TEXT))
            name_metrics = QFontMetricsF(name_font)
            line_height = name_metrics.height()
            name_rect = tile.adjusted(7, 5, -6, -2)
            painter.drawText(
                QRectF(name_rect.left(), name_rect.top(), name_rect.width(), line_height),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                name_metrics.elidedText(
                    name,
                    Qt.TextElideMode.ElideRight,
                    max(0, int(name_rect.width())),
                ),
            )
            if tile.height() >= line_height + 24:
                painter.setFont(size_font)
                painter.setPen(QColor(theme.TEXT_MUTED))
                painter.drawText(
                    QRectF(name_rect.left(), name_rect.top() + line_height + 2, name_rect.width(), 15),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    util.format_bytes(placement.entry.size),
                )
            painter.restore()

        if not self._entries:
            painter.setPen(QColor(theme.TEXT_DIM))
            painter.drawText(
                self.rect().adjusted(20, 20, -20, -20),
                Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.TextWordWrap,
                "No readable folder sizes to map",
            )
        painter.end()

    def mousePressEvent(self, event: object) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self._selected = self._entry_at(event.position().toPoint())
            self.selection_changed.emit(self._selected)
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: object) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            entry = self._entry_at(event.position().toPoint())
            if entry is not None and entry.path:
                self.activated.emit(entry)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event: object) -> None:
        self._hovered = self._entry_at(event.position().toPoint())
        self.setToolTip(self._tooltip(self._hovered))
        self.setCursor(
            Qt.CursorShape.PointingHandCursor
            if self._hovered is not None and self._hovered.path
            else Qt.CursorShape.ArrowCursor
        )
        super().mouseMoveEvent(event)

    def leaveEvent(self, event: object) -> None:
        self._hovered = None
        self.setToolTip(self._tooltip(None))
        self.setCursor(Qt.CursorShape.ArrowCursor)
        super().leaveEvent(event)

    def keyPressEvent(self, event: object) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._selected is not None and self._selected.path:
                self.activated.emit(self._selected)
                event.accept()
                return
        if event.key() == Qt.Key.Key_Backspace:
            self.back_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event: object) -> None:
        self._rebuild_layout()
        super().resizeEvent(event)
