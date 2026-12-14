"""Tests for the dataset folder browser."""

# Standard Library
from pathlib import Path

# Third-party
import cv2
import numpy as np
from PySide6.QtCore import Qt

# Local
from pixel_viewer.browser import FolderBrowser, child_folders, first_viewable_folder, viewable_count


def _write_png(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.zeros((4, 4, 3), dtype=np.uint8))


def test_first_viewable_folder_prefers_natural_order_and_skips_empty_branches(tmp_path: Path) -> None:
    nested = tmp_path / "a" / "images"
    later = tmp_path / "b"
    (tmp_path / "scene").mkdir()
    _write_png(later / "frame.png")
    _write_png(nested / "frame.png")

    assert first_viewable_folder(tmp_path) == nested
    assert [path.name for path in child_folders(tmp_path)] == ["a", "b"]
    assert viewable_count(nested) == 1
    assert viewable_count(tmp_path / "scene") == 0


def test_clicking_parent_unfolds_and_clicking_leaf_emits_exactly_once(qtbot, tmp_path: Path) -> None:
    images = tmp_path / "cassini" / "images"
    masks = tmp_path / "cassini" / "masks"
    (tmp_path / "cassini" / "scene").mkdir(parents=True)
    _write_png(images / "0001.png")
    _write_png(masks / "0001.png")

    browser = FolderBrowser()
    qtbot.addWidget(browser)
    chosen: list[Path] = []
    browser.folder_selected.connect(chosen.append)

    assert browser.set_root(tmp_path)
    cassini = browser.tree.topLevelItem(0)
    assert cassini is not None
    assert cassini.text(0) == "cassini"
    assert not cassini.isExpanded()

    # Clicking grouping-only parent unfolds it without emitting folder_selected
    browser.tree.itemClicked.emit(cassini, 0)
    assert chosen == []
    assert cassini.isExpanded()
    names = [child.text(0) for i in range(cassini.childCount()) if (child := cassini.child(i)) is not None]
    assert names == ["images", "masks"]

    # Selecting + clicking leaf emits folder_selected exactly once (no double emission)
    leaf = cassini.child(0)
    assert leaf is not None
    browser.tree.setCurrentItem(leaf)
    browser.tree.itemClicked.emit(leaf, 0)
    assert chosen == [images.resolve()]


def test_filter_matches_nested_folders_and_escape_clears(qtbot, tmp_path: Path) -> None:
    _write_png(tmp_path / "train" / "images" / "a.png")
    _write_png(tmp_path / "train" / "masks" / "a.png")
    _write_png(tmp_path / "val" / "images" / "b.png")

    browser = FolderBrowser()
    qtbot.addWidget(browser)
    browser.show()
    browser.set_root(tmp_path)

    escaped: list[bool] = []
    browser.escape_requested.connect(lambda: escaped.append(True))

    browser.filter_input.setText("masks")
    train_item = browser.tree.topLevelItem(0)
    val_item = browser.tree.topLevelItem(1)
    assert train_item is not None and val_item is not None
    assert not train_item.isHidden()
    assert train_item.isExpanded()
    assert val_item.isHidden()

    qtbot.keyClick(browser.filter_input, Qt.Key.Key_Escape)
    assert browser.filter_input.text() == ""
    assert not val_item.isHidden()
    assert escaped == [True]


def test_refresh_and_parent_navigation(qtbot, tmp_path: Path) -> None:
    sub = tmp_path / "dataset"
    _write_png(sub / "cam_a" / "01.png")

    browser = FolderBrowser()
    qtbot.addWidget(browser)
    browser.set_root(sub)
    assert browser.tree.topLevelItemCount() == 1

    # New folder appears on refresh
    _write_png(sub / "cam_b" / "01.png")
    browser.refresh()
    assert browser.tree.topLevelItemCount() == 2

    # Clicking Up emits parent_requested with sub.parent
    parents: list[Path] = []
    browser.parent_requested.connect(parents.append)
    browser.up_button.click()
    assert parents == [sub.resolve().parent]
