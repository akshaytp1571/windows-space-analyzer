"""Tests for the Overview folder treemap's data and layout."""

from __future__ import annotations

import importlib
import os
import random
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from space_analyzer.models import DriveInfo, ScanNode, ScanResult
from space_analyzer.ui.treemap_layout import entries_for_node, squarify


def _pyside_available() -> bool:
    try:
        importlib.import_module("PySide6.QtWidgets")
    except (ImportError, OSError):
        return False
    return True


class TreemapEntryTests(unittest.TestCase):
    def test_entries_include_real_folders_summary_and_residual_without_overlap(self) -> None:
        large = ScanNode(r"X:\\large", "large", size=500)
        small = ScanNode(r"X:\\small", "small", size=250)
        omitted = ScanNode("", "3 smaller folders", size=150)
        root = ScanNode(r"X:\\", r"X:\\", size=1000, children=[small, omitted, large])

        entries = entries_for_node(root)

        self.assertEqual([entry.kind for entry in entries], ["folder", "folder", "summary", "residual"])
        self.assertEqual([entry.size for entry in entries], [500, 250, 150, 100])
        self.assertEqual(sum(entry.size for entry in entries), root.size)
        self.assertEqual(entries[0].path, large.path)
        self.assertEqual(entries[2].path, "")
        self.assertEqual(entries[3].path, "")
        self.assertEqual(entries[3].name, "Direct and deeper content")

    def test_leaf_becomes_direct_and_deeper_content(self) -> None:
        entries = entries_for_node(ScanNode(r"X:\\leaf", "leaf", size=42))
        self.assertEqual([(entry.kind, entry.size) for entry in entries], [("residual", 42)])

    def test_zero_sized_children_do_not_create_invisible_tiles(self) -> None:
        root = ScanNode(
            r"X:\\",
            r"X:\\",
            size=20,
            children=[ScanNode(r"X:\\empty", "empty", size=0)],
        )
        entries = entries_for_node(root)
        self.assertEqual([(entry.kind, entry.size) for entry in entries], [("residual", 20)])


class SquarifyTests(unittest.TestCase):
    def test_layout_covers_canvas_without_overlap_and_keeps_every_positive_entry(self) -> None:
        entries = [
            entries_for_node(ScanNode(f"X:\\{index}", f"folder {index}", size=size))[0]
            for index, size in enumerate((810, 100, 53, 21, 10, 6))
        ]
        placements = squarify(entries, 517, 263)

        self.assertEqual(len(placements), len(entries))
        self.assertAlmostEqual(sum(item.rect.area for item in placements), 517 * 263, delta=0.01)
        for item in placements:
            self.assertGreater(item.rect.width, 0)
            self.assertGreater(item.rect.height, 0)
            self.assertGreaterEqual(item.rect.x, 0)
            self.assertGreaterEqual(item.rect.y, 0)
            self.assertLessEqual(item.rect.x + item.rect.width, 517.000001)
            self.assertLessEqual(item.rect.y + item.rect.height, 263.000001)
        for index, first in enumerate(placements):
            for second in placements[index + 1:]:
                overlap_width = min(first.rect.x + first.rect.width, second.rect.x + second.rect.width) - max(first.rect.x, second.rect.x)
                overlap_height = min(first.rect.y + first.rect.height, second.rect.y + second.rect.height) - max(first.rect.y, second.rect.y)
                self.assertFalse(overlap_width > 1e-7 and overlap_height > 1e-7)

    def test_zero_dimensions_and_non_positive_entries_have_no_placements(self) -> None:
        entry = entries_for_node(ScanNode(r"X:\\leaf", "leaf", size=4))[0]
        self.assertEqual(squarify([entry], 0, 10), [])
        self.assertEqual(squarify([entry], 10, 0), [])
        self.assertEqual(squarify([], 10, 10), [])

    def test_layout_is_deterministic_for_equal_sizes(self) -> None:
        root = ScanNode(
            r"X:\\",
            r"X:\\",
            size=200,
            children=[
                ScanNode(r"X:\\beta", "beta", size=100),
                ScanNode(r"X:\\alpha", "alpha", size=100),
            ],
        )
        entries = entries_for_node(root)
        first = [(item.entry.name, item.rect) for item in squarify(entries, 300, 180)]
        second = [(item.entry.name, item.rect) for item in squarify(entries, 300, 180)]
        self.assertEqual(first, second)
        self.assertEqual([name for name, _rect in first], ["alpha", "beta"])

    def test_layout_retains_the_scanners_full_200_child_limit(self) -> None:
        generator = random.Random(41)
        entries = [
            entries_for_node(
                ScanNode(
                    f"X:/{index}",
                    f"folder {index:03d}",
                    size=generator.randint(1, 1_000_000),
                )
            )[0]
            for index in range(200)
        ]

        placements = squarify(entries, 883, 421)

        self.assertEqual(len(placements), 200)
        self.assertAlmostEqual(
            sum(item.rect.area for item in placements), 883 * 421, delta=0.01
        )
        self.assertTrue(
            all(item.rect.width > 0 and item.rect.height > 0 for item in placements)
        )


@unittest.skipUnless(_pyside_available(), "PySide6 is not installed")
class TreemapPageTests(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance()
        if cls.app is None:
            cls.app = QApplication(["windows-space-analyzer-treemap-tests"])

    def test_tree_map_switch_drill_up_and_open_only_real_folder_paths(self) -> None:
        from space_analyzer import system
        from space_analyzer.ui.pages.overview import OverviewPage
        from space_analyzer.ui.state import AppState
        from space_analyzer.ui.treemap_layout import TreemapEntry

        state = AppState(admin=False)
        folder = ScanNode(r"X:\\large", "large", size=500)
        summary = ScanNode("", "2 smaller folders", size=250)
        root = ScanNode(r"X:\\", r"X:\\", size=1000, children=[folder, summary])
        scan = ScanResult(root=r"X:\\", root_node=root, total_size=1000)
        info = DriveInfo(root=r"X:\\", total=1200, used=1000, free=200)
        with (
            mock.patch.object(system, "fixed_drives", return_value=[r"X:\\"]),
            mock.patch.object(system, "drive_info", return_value=info),
        ):
            page = OverviewPage(state)
            self.addCleanup(page.close)
            state.set_scan(scan)

        page._set_folder_view("treemap")
        self.assertIs(page._folder_stack.currentWidget(), page._treemap)
        self.assertFalse(page._tree_view_button.isChecked())
        self.assertTrue(page._map_view_button.isChecked())

        folder_entry = next(entry for entry in page._treemap._entries if entry.kind == "folder")
        page._treemap._selected = folder_entry
        page._on_treemap_selection(folder_entry)
        self.assertTrue(page._open_button.isEnabled())
        self.assertTrue(page._enter_button.isEnabled())
        with mock.patch.object(system, "open_in_explorer") as open_folder:
            page._open_selected()
        open_folder.assert_called_once_with(folder.path)

        page._enter_selected_tile()
        self.assertEqual(len(page._treemap_stack), 2)
        self.assertIs(page._treemap_stack[-1], folder)
        page._treemap_up()
        self.assertEqual(len(page._treemap_stack), 1)

        aggregate = next(entry for entry in page._treemap._entries if entry.kind == "summary")
        page._treemap._selected = aggregate
        page._on_treemap_selection(aggregate)
        self.assertFalse(page._open_button.isEnabled())
        self.assertFalse(page._enter_button.isEnabled())
        with mock.patch.object(system, "open_in_explorer") as open_folder:
            page._open_selected()
            page._enter_selected_tile()
        open_folder.assert_not_called()
        self.assertEqual(len(page._treemap_stack), 1)
        self.assertIsInstance(aggregate, TreemapEntry)

        residual = next(entry for entry in page._treemap._entries if entry.kind == "residual")
        page._treemap._selected = residual
        page._on_treemap_selection(residual)
        self.assertFalse(page._open_button.isEnabled())
        self.assertFalse(page._enter_button.isEnabled())
        with mock.patch.object(system, "open_in_explorer") as open_folder:
            page._open_selected()
            page._enter_selected_tile()
        open_folder.assert_not_called()
        self.assertEqual(len(page._treemap_stack), 1)

    def test_treemap_mouse_selection_and_activation_ignore_aggregate_tiles(self) -> None:
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest

        from space_analyzer.ui.treemap import TreemapWidget

        folder = ScanNode(r"X:\folder", "folder", size=500)
        summary = ScanNode("", "smaller folders", size=500)
        widget = TreemapWidget()
        widget.resize(420, 240)
        widget.set_node(ScanNode("X:" + chr(92), "X:", size=1000, children=[folder, summary]))
        widget.show()
        self.app.processEvents()
        self.addCleanup(widget.close)

        activated = []
        widget.activated.connect(activated.append)
        folder_placement = next(item for item in widget.placements if item.entry.path)
        folder_point = QPoint(
            int(folder_placement.rect.x + folder_placement.rect.width / 2),
            int(folder_placement.rect.y + folder_placement.rect.height / 2),
        )
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=folder_point)
        self.assertEqual(widget.selected_entry, folder_placement.entry)
        QTest.mouseDClick(widget, Qt.MouseButton.LeftButton, pos=folder_point)
        self.assertEqual(activated, [folder_placement.entry])

        summary_placement = next(item for item in widget.placements if item.entry.kind == "summary")
        summary_point = QPoint(
            int(summary_placement.rect.x + summary_placement.rect.width / 2),
            int(summary_placement.rect.y + summary_placement.rect.height / 2),
        )
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=summary_point)
        QTest.mouseDClick(widget, Qt.MouseButton.LeftButton, pos=summary_point)
        self.assertEqual(activated, [folder_placement.entry])


if __name__ == "__main__":
    unittest.main()
