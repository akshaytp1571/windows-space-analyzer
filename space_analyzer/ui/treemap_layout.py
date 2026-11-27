"""Pure layout and display data for the Overview folder treemap."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from space_analyzer.models import ScanNode


EntryKind = Literal["folder", "summary", "residual"]


@dataclass(frozen=True)
class TreemapEntry:
    """One scanned-data tile. Only folder entries with a real path are navigable."""

    name: str
    size: int
    kind: EntryKind
    node: ScanNode | None = None

    @property
    def path(self) -> str:
        """The real folder path, or an empty string for aggregate tiles."""
        if self.kind != "folder" or self.node is None:
            return ""
        return self.node.path


@dataclass(frozen=True)
class Rect:
    """A floating-point rectangle returned by the pure treemap layout."""

    x: float
    y: float
    width: float
    height: float

    @property
    def area(self) -> float:
        return self.width * self.height


@dataclass(frozen=True)
class TreemapPlacement:
    """An entry and its allocated rectangle."""

    entry: TreemapEntry
    rect: Rect


def entries_for_node(node: ScanNode) -> list[TreemapEntry]:
    """Build disjoint immediate-child and residual tiles for one scanned folder.

    ScanNode.size includes descendants. Synthetic pathless children summarize
    folders omitted by the scanner's child limit. Any remaining bytes are direct
    files and/or deeper content folded into this node by the scan depth limit.
    """
    folders = sorted(
        (child for child in node.children if child.path and child.size > 0),
        key=lambda child: (-child.size, child.name.casefold(), child.path.casefold()),
    )
    summaries = sorted(
        (child for child in node.children if not child.path and child.size > 0),
        key=lambda child: (-child.size, child.name.casefold()),
    )
    entries = [TreemapEntry(child.name, child.size, "folder", child) for child in folders]
    entries.extend(TreemapEntry(child.name, child.size, "summary", child) for child in summaries)

    represented = sum(max(0, child.size) for child in node.children)
    residual = max(0, node.size - represented)
    if residual:
        entries.append(TreemapEntry("Direct and deeper content", residual, "residual"))
    return entries


def squarify(entries: list[TreemapEntry], width: float, height: float) -> list[TreemapPlacement]:
    """Lay out positive entries with a deterministic squarified treemap.

    The full input rectangle is partitioned without overlap. Visual gutters are
    intentionally left to the painter so hit testing can still use the allocated
    rectangles and every positive entry remains represented.
    """
    width = max(0.0, float(width))
    height = max(0.0, float(height))
    items = [entry for entry in entries if entry.size > 0]
    total = sum(entry.size for entry in items)
    if width <= 0 or height <= 0 or total <= 0:
        return []

    items.sort(
        key=lambda entry: (
            -entry.size,
            entry.name.casefold(),
            entry.path.casefold(),
            entry.kind,
        )
    )
    remaining = [entry.size * width * height / total for entry in items]
    pending = list(zip(items, remaining))
    x, y, w, h = 0.0, 0.0, width, height
    placements: list[TreemapPlacement] = []

    while pending and w > 0 and h > 0:
        side = min(w, h)
        row: list[tuple[TreemapEntry, float]] = []
        row_area = 0.0
        while pending:
            candidate = pending[0]
            candidate_row = row + [candidate]
            candidate_area = row_area + candidate[1]
            if not row or _worst_ratio(
                candidate_row, candidate_area, side
            ) <= _worst_ratio(row, row_area, side):
                row.append(pending.pop(0))
                row_area += candidate[1]
            else:
                break

        if w >= h:
            strip_width = min(w, row_area / h)
            cursor_y = y
            for index, (entry, area) in enumerate(row):
                tile_height = h - (cursor_y - y) if index == len(row) - 1 else min(h, area / strip_width)
                placements.append(TreemapPlacement(entry, Rect(x, cursor_y, strip_width, tile_height)))
                cursor_y += tile_height
            x += strip_width
            w = max(0.0, width - x)
        else:
            strip_height = min(h, row_area / w)
            cursor_x = x
            for index, (entry, area) in enumerate(row):
                tile_width = w - (cursor_x - x) if index == len(row) - 1 else min(w, area / strip_height)
                placements.append(TreemapPlacement(entry, Rect(cursor_x, y, tile_width, strip_height)))
                cursor_x += tile_width
            y += strip_height
            h = max(0.0, height - y)

    return placements


def _worst_ratio(row: list[tuple[TreemapEntry, float]], area: float, side: float) -> float:
    """Return the worst aspect ratio in a prospective row."""
    if not row or area <= 0 or side <= 0:
        return float("inf")
    areas = [tile_area for _entry, tile_area in row if tile_area > 0]
    if not areas:
        return float("inf")
    smallest = min(areas)
    largest = max(areas)
    side_squared = side * side
    area_squared = area * area
    return max(
        side_squared * largest / area_squared,
        area_squared / (side_squared * smallest),
    )
