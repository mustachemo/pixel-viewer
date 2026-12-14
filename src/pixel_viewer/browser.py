"""Left-hand dataset folder tree with cached scanning, filtering, and parent navigation."""

# ================================== Imports ================================== #
# Standard Library
import os
from pathlib import Path

# Third-party
from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QKeyEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

# Local
from pixel_viewer.images import VIEWABLE_SUFFIXES, natural_sort_key

# ================================== Constants ================================ #
_PATH_ROLE = Qt.ItemDataRole.UserRole
_PLACEHOLDER_ROLE = Qt.ItemDataRole.UserRole + 1
_COUNT_ROLE = Qt.ItemDataRole.UserRole + 2
_SKIP_DIRS = frozenset(
    {
        "__MACOSX",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "venv",
    }
)
COUNT_COLOR = QColor(138, 148, 168)


# ================================== Listing ================================== #
def viewable_count(folder: Path) -> int:
    """Counts viewable images, GIFs, and videos sitting directly inside ``folder``."""
    count = 0
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                name = entry.name
                if name.startswith("."):
                    continue
                _, ext = os.path.splitext(name)
                if ext.lower() in VIEWABLE_SUFFIXES and entry.is_file():
                    count += 1
    except OSError:
        return 0
    return count


def first_viewable_folder(root: Path) -> Path | None:
    """Returns the first folder under ``root`` (natural order) containing a viewable file.

    ``root`` itself is checked before its children. Symlink cycles and skipped directories are ignored.
    """
    seen: set[Path] = set()

    def walk(folder: Path) -> Path | None:
        try:
            resolved = folder.resolve()
        except OSError:
            return None
        if resolved in seen:
            return None
        seen.add(resolved)
        if viewable_count(folder) > 0:
            return folder
        subdirs: list[Path] = []
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    if entry.name.startswith(".") or entry.name in _SKIP_DIRS:
                        continue
                    if entry.is_dir():
                        subdirs.append(Path(entry.path))
        except OSError:
            return None
        subdirs.sort(key=natural_sort_key)
        for child in subdirs:
            found = walk(child)
            if found is not None:
                return found
        return None

    return walk(root)


def child_folders(folder: Path) -> list[Path]:
    """Direct subfolders of ``folder`` in natural order that contain at least one viewable file."""
    subdirs: list[Path] = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name.startswith(".") or entry.name in _SKIP_DIRS:
                    continue
                if entry.is_dir():
                    path = Path(entry.path)
                    if first_viewable_folder(path) is not None:
                        subdirs.append(path)
    except OSError:
        return []
    subdirs.sort(key=natural_sort_key)
    return subdirs


# =================================== Panel =================================== #
class FolderBrowser(QWidget):
    """Left-hand folder tree for browsing a dataset without losing keyboard shortcuts.

    Only folders that lead to images, GIFs, or videos are listed. Clicking a folder with direct files emits
    ``folder_selected`` once. Clicking a grouping-only parent folder toggles its expansion without changing the
    current image.

    Signals:
        folder_selected: Emitted when the user clicks or activates a folder containing viewable files.
        parent_requested: Emitted when the user clicks Up to browse ``root.parent``.
        escape_requested: Emitted when the user presses Escape in the filter input to return focus to the canvas.
    """

    folder_selected = Signal(Path)
    parent_requested = Signal(Path)
    escape_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        """Builds an empty dataset browser panel.

        Args:
            parent: Owning widget.
        """
        super().__init__(parent)
        self.setObjectName("folder_panel")
        self.setMinimumWidth(200)
        # * A plain QWidget ignores stylesheet backgrounds unless this is set.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._root: Path | None = None
        self._selected_folder: Path | None = None
        self._count_cache: dict[Path, int] = {}
        self._children_cache: dict[Path, list[Path]] = {}

        # ------------------------------- Header ------------------------------ #
        self.title = QLabel("Folders")
        self.title.setObjectName("folder_title")
        font = QFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont))
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        self.title.setFont(font)

        self.up_button = QPushButton("↑")
        self.up_button.setObjectName("folder_nav_button")
        self.up_button.setToolTip("Go to parent folder")
        self.up_button.setFixedSize(24, 22)
        self.up_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.up_button.setEnabled(False)
        self.up_button.clicked.connect(self._go_up)

        self.refresh_button = QPushButton("↻")
        self.refresh_button.setObjectName("folder_nav_button")
        self.refresh_button.setToolTip("Refresh folder tree")
        self.refresh_button.setFixedSize(24, 22)
        self.refresh_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.refresh_button.setEnabled(False)
        self.refresh_button.clicked.connect(self.refresh)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(4)
        header.addWidget(self.title, 1)
        header.addWidget(self.up_button)
        header.addWidget(self.refresh_button)

        # ------------------------------- Filter ------------------------------ #
        self.filter_input = QLineEdit()
        self.filter_input.setObjectName("folder_filter")
        self.filter_input.setPlaceholderText("Filter folders…")
        self.filter_input.setClearButtonEnabled(True)
        self.filter_input.textChanged.connect(self._apply_filter)
        self.filter_input.installEventFilter(self)

        # -------------------------------- Tree ------------------------------- #
        self.tree = QTreeWidget()
        self.tree.setObjectName("folder_browser")
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.setRootIsDecorated(True)
        self.tree.setIndentation(14)
        self.tree.setAnimated(False)
        self.tree.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, self.tree.header().ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, self.tree.header().ResizeMode.ResizeToContents)
        self.tree.itemClicked.connect(self._on_clicked)
        self.tree.itemActivated.connect(self._on_activated)
        self.tree.itemExpanded.connect(self._on_expanded)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 8, 8)
        layout.setSpacing(6)
        layout.addLayout(header)
        layout.addWidget(self.filter_input)
        layout.addWidget(self.tree, 1)
        self.hide()

    # ------------------------------- Properties ------------------------------ #
    @property
    def root(self) -> Path | None:
        """Dataset root currently displayed in the tree, if any."""
        return self._root

    # -------------------------------- Public --------------------------------- #
    def set_root(self, root: Path) -> bool:
        """Populates the tree with ``root`` and its viewable subfolders.

        Returns:
            True when ``root`` has at least one subfolder with viewable files (so auto-showing is useful).
        """
        resolved = root.expanduser().resolve()
        self._root = resolved
        self._count_cache.clear()
        self._children_cache.clear()
        self.tree.clear()
        self.filter_input.blockSignals(True)
        self.filter_input.clear()
        self.filter_input.blockSignals(False)

        self.title.setText(resolved.name or str(resolved))
        self.title.setToolTip(str(resolved))
        self.up_button.setEnabled(resolved.parent != resolved)
        self.refresh_button.setEnabled(True)

        children = self._cached_children(resolved)
        root_count = self._cached_count(resolved)
        if root_count > 0:
            self.tree.addTopLevelItem(self._item(resolved, include_children=False))
        for child in children:
            self.tree.addTopLevelItem(self._item(child))
        self.tree.resizeColumnToContents(1)
        return bool(children)

    def refresh(self) -> None:
        """Clears cached directory listings and rebuilds the tree while preserving selection."""
        if self._root is None:
            return
        previous = self._selected_folder
        query = self.filter_input.text()
        self.set_root(self._root)
        if query:
            self.filter_input.setText(query)
        if previous is not None:
            self.select(previous)

    def select(self, folder: Path) -> None:
        """Highlights ``folder`` and expands its ancestors without emitting ``folder_selected``."""
        self._selected_folder = folder.resolve()
        item = self._ensure_item(self._selected_folder)
        if item is None:
            return
        self.tree.blockSignals(True)
        ancestor = item.parent()
        while ancestor is not None:
            ancestor.setExpanded(True)
            ancestor = ancestor.parent()
        self.tree.setCurrentItem(item)
        self.tree.scrollToItem(item)
        self.tree.blockSignals(False)

    # ------------------------------- Events ---------------------------------- #
    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Clears the filter and returns focus to the canvas on Escape."""
        if (
            watched is self.filter_input
            and event.type() == QEvent.Type.KeyPress
            and isinstance(event, QKeyEvent)
            and event.key() == Qt.Key.Key_Escape
        ):
            if self.filter_input.text():
                self.filter_input.clear()
            self.escape_requested.emit()
            return True
        return super().eventFilter(watched, event)

    # ------------------------------- Internals ------------------------------- #
    def _cached_count(self, folder: Path) -> int:
        resolved = folder.resolve()
        if resolved not in self._count_cache:
            self._count_cache[resolved] = viewable_count(resolved)
        return self._count_cache[resolved]

    def _cached_children(self, folder: Path) -> list[Path]:
        resolved = folder.resolve()
        if resolved not in self._children_cache:
            self._children_cache[resolved] = child_folders(resolved)
        return self._children_cache[resolved]

    def _item(self, folder: Path, *, include_children: bool = True) -> QTreeWidgetItem:
        """Builds one tree row with name, muted file-count badge, and lazy child placeholder."""
        resolved = folder.resolve()
        count = self._cached_count(resolved)
        item = QTreeWidgetItem([folder.name, str(count) if count else ""])
        item.setData(0, _PATH_ROLE, str(resolved))
        item.setData(0, _COUNT_ROLE, count)
        item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        item.setForeground(1, COUNT_COLOR)
        item.setToolTip(0, str(resolved))
        if include_children and self._has_viewable_subdir(resolved):
            placeholder = QTreeWidgetItem()
            placeholder.setData(0, _PLACEHOLDER_ROLE, True)
            item.addChild(placeholder)
        return item

    def _has_viewable_subdir(self, folder: Path) -> bool:
        """Fast check for whether ``folder`` has at least one viewable child directory."""
        if folder in self._children_cache:
            return bool(self._children_cache[folder])
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    if entry.name.startswith(".") or entry.name in _SKIP_DIRS:
                        continue
                    if entry.is_dir() and first_viewable_folder(Path(entry.path)) is not None:
                        return True
        except OSError:
            return False
        return False

    def _populate_children(self, item: QTreeWidgetItem) -> None:
        """Replaces a lazy placeholder with actual child folder rows."""
        first = item.child(0) if item.childCount() == 1 else None
        if first is not None and first.data(0, _PLACEHOLDER_ROLE):
            item.takeChild(0)
            folder = self._path_of(item)
            if folder is None:
                return
            for child in self._cached_children(folder):
                item.addChild(self._item(child))

    def _on_expanded(self, item: QTreeWidgetItem) -> None:
        """Populates child rows the first time a folder is expanded."""
        self._populate_children(item)
        self.tree.resizeColumnToContents(1)

    def _on_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        """Plays a folder with direct files, or toggles expansion for a grouping-only parent."""
        folder = self._path_of(item)
        if folder is None:
            return
        count = int(item.data(0, _COUNT_ROLE) or 0)
        if count > 0:
            self._selected_folder = folder
            self.folder_selected.emit(folder)
            return
        if item.childCount() > 0:
            item.setExpanded(not item.isExpanded())

    def _on_activated(self, item: QTreeWidgetItem, _column: int) -> None:
        """Handles Enter/Return or double-click on a folder row."""
        folder = self._path_of(item)
        if folder is None:
            return
        count = int(item.data(0, _COUNT_ROLE) or 0)
        if count > 0:
            self._selected_folder = folder
            self.folder_selected.emit(folder)

    def _go_up(self) -> None:
        """Requests opening the parent directory of the current dataset root."""
        if self._root is not None and self._root.parent != self._root:
            self.parent_requested.emit(self._root.parent)

    def _apply_filter(self, text: str) -> None:
        """Filters tree items by case-insensitive substring match on folder name."""
        query = text.strip().lower()

        def visit(item: QTreeWidgetItem) -> bool:
            if item.data(0, _PLACEHOLDER_ROLE):
                return False
            if query:
                self._populate_children(item)
            name_matches = not query or query in item.text(0).lower()
            child_matches = False
            for idx in range(item.childCount()):
                child = item.child(idx)
                if child is not None and visit(child):
                    child_matches = True
            visible = name_matches or child_matches
            item.setHidden(not visible)
            if query and child_matches:
                item.setExpanded(True)
            return visible

        for idx in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(idx)
            if top is not None:
                visit(top)

    def _ensure_item(self, folder: Path) -> QTreeWidgetItem | None:
        """Expands ancestors of ``folder`` and returns its corresponding tree item."""
        root = self._root
        if root is None:
            return None
        try:
            resolved = folder.resolve()
            relative = resolved.relative_to(root.resolve())
        except (OSError, ValueError):
            return None
        if relative == Path("."):
            for index in range(self.tree.topLevelItemCount()):
                candidate = self.tree.topLevelItem(index)
                candidate_path = None if candidate is None else self._path_of(candidate)
                if candidate_path is not None and candidate_path.resolve() == resolved:
                    return candidate
            return None
        parent: QTreeWidgetItem | None = None
        current = root
        item: QTreeWidgetItem | None = None
        for part in relative.parts:
            current = current / part
            siblings = self.tree.topLevelItemCount() if parent is None else parent.childCount()
            item = None
            for index in range(siblings):
                candidate = self.tree.topLevelItem(index) if parent is None else parent.child(index)
                candidate_path = None if candidate is None else self._path_of(candidate)
                if candidate_path is not None and candidate_path.resolve() == current.resolve():
                    item = candidate
                    break
            if item is None:
                return None
            self._populate_children(item)
            parent = item
        return item

    @staticmethod
    def _path_of(item: QTreeWidgetItem) -> Path | None:
        """Folder stored on ``item``, or None for a placeholder row."""
        raw = item.data(0, _PATH_ROLE)
        if not raw:
            return None
        return Path(str(raw))
