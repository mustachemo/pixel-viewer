"""Tests for the main window: folder browsing, status bar and error reporting."""

# Standard Library
from pathlib import Path

# Third-party
import cv2
import numpy as np
import pytest
from PIL import Image
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QLabel, QMessageBox, QPushButton, QToolBar

# Local
from pixel_viewer.app import ExportDialog, MainWindow, main


# ================================== Fixtures ================================= #
@pytest.fixture
def frames(tmp_path: Path) -> Path:
    """A folder of three same-size color frames."""
    for number in (1, 2, 10):
        pixels = np.zeros((300, 400, 3), dtype=np.uint8)
        pixels[:, :, 1] = number
        cv2.imwrite(str(tmp_path / f"frame_{number}.png"), pixels)
    return tmp_path


@pytest.fixture
def window(qtbot) -> MainWindow:
    """A shown 800×600 main window with no image."""
    main_window = MainWindow()
    qtbot.addWidget(main_window)
    main_window.resize(800, 600)
    main_window.show()
    return main_window


# =================================== Browsing ================================ #
def test_empty_state_opens_the_file_dialog(window: MainWindow) -> None:
    button = window.findChild(QPushButton, "open_image_button")

    assert button is not None and button.isVisible()
    button.click()

    dialog = window.findChild(QFileDialog)
    assert dialog is not None and dialog.isVisible()


def test_empty_state_hides_once_an_image_is_open(window: MainWindow, frames: Path) -> None:
    window.open_path(frames)

    assert not window.empty_state.isVisible()
    assert window.dial.isVisible()
    assert window.dial.count == 3


def test_dial_is_hidden_with_no_folder(window: MainWindow) -> None:
    assert not window.dial.isVisible()


def test_scrolling_the_dial_steps_to_the_next_image(window: MainWindow, frames: Path) -> None:
    window.open_path(frames)
    local = QPointF(window.dial.width() / 2, window.dial.height() / 2)
    event = QWheelEvent(
        local,
        QPointF(window.dial.mapToGlobal(local.toPoint())),
        QPoint(0, 0),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.ScrollUpdate,
        False,
    )

    QApplication.sendEvent(window.dial, event)

    assert window.canvas.image.path.name == "frame_2.png"
    assert window.dial.index == 1
    assert window.dial.label == "frame_2.png"


def test_dial_rolls_from_a_still_image_to_a_gif(window: MainWindow, tmp_path: Path) -> None:
    _write_gif(tmp_path / "clip.gif")
    still = np.zeros((30, 40, 3), dtype=np.uint8)
    still[:, :, 1] = 180
    cv2.imwrite(str(tmp_path / "still.png"), still)
    window.open_path(tmp_path / "still.png")

    assert window.dial.isVisible()
    assert window.dial.count == 2
    assert window.dial.label == "still.png"
    assert not window.clip_bar.isVisible()

    local = QPointF(window.dial.width() / 2, window.dial.height() / 2)
    event = QWheelEvent(
        local,
        QPointF(window.dial.mapToGlobal(local.toPoint())),
        QPoint(0, 0),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.ScrollUpdate,
        False,
    )
    QApplication.sendEvent(window.dial, event)

    assert window.canvas.image.path.name == "clip.gif"
    assert window.dial.label == "clip.gif"
    assert window.clip_bar.isVisible()


def test_arrow_navigation_keeps_zoom_and_position(window: MainWindow, frames: Path) -> None:
    assert window.open_path(frames / "frame_1.png")
    window.canvas.zoom_by_steps(3, QPointF(50, 50))
    zoom = window.canvas.zoom
    centre = window.canvas.screen_to_image(QPointF(100, 100))

    window.next_action.trigger()

    assert window.canvas.image.path.name == "frame_2.png"
    assert window.canvas.zoom == zoom
    assert window.canvas.screen_to_image(QPointF(100, 100)) == centre
    assert window.position_label.text() == "2 / 3"


def test_navigation_stops_at_folder_bounds(window: MainWindow, frames: Path) -> None:
    window.open_path(frames)

    assert not window.previous_action.isEnabled()
    window.last_action.trigger()
    assert window.canvas.image.path.name == "frame_10.png"
    assert not window.next_action.isEnabled()
    assert window.previous_action.isEnabled()


def test_toggle_gray_updates_mode(window: MainWindow, frames: Path) -> None:
    window.open_path(frames)

    window.toggle_gray_action.trigger()

    assert window.canvas.is_gray
    assert window.gray_action.isChecked()
    assert window.mode_label.text() == "Grayscale"


def test_status_bar_tracks_cursor(window: MainWindow) -> None:
    window.canvas.cursor_moved.emit((12, 345))

    assert window.cursor_label.text() == "x    12  y   345"


def test_open_dialog_is_non_blocking_and_opens_selection(window: MainWindow, frames: Path) -> None:
    window.open_file_dialog()

    dialog = window.findChild(QFileDialog)
    assert dialog is not None and dialog.isVisible()
    dialog.fileSelected.emit(str(frames / "frame_2.png"))

    assert window.canvas.image.path.name == "frame_2.png"


# ==================================== Errors ================================= #
def test_unsupported_file_stays_on_the_launch_screen(window: MainWindow, tmp_path: Path) -> None:
    notes = tmp_path / "notes.txt"
    notes.write_text("x")

    assert not window.open_path(notes)

    error = window.findChild(QLabel, "empty_error")
    assert error is not None and error.isVisible()
    assert "Unsupported file type" in error.text()
    assert window.findChild(QMessageBox) is None
    assert window.findChild(QPushButton, "open_image_button").isEnabled()


def test_empty_folder_leaves_the_window_clickable(window: MainWindow, tmp_path: Path) -> None:
    assert not window.open_path(tmp_path)

    error = window.findChild(QLabel, "empty_error")
    assert error is not None and error.isVisible()
    assert "No supported images or videos" in error.text()
    window.findChild(QPushButton, "open_image_button").click()

    dialog = window.findChild(QFileDialog)
    assert dialog is not None and dialog.isVisible()


def test_playback_advances_and_loops(window: MainWindow, frames: Path, qtbot) -> None:
    window.open_path(frames)
    window.speed_slider.setValue(100)
    assert window.speed_label.text() == "0.1 s"
    assert not window.play_action.isChecked()

    window.play_action.trigger()
    qtbot.waitUntil(lambda: window.canvas.image.path.name == "frame_2.png", timeout=2000)
    window._go_to(len(window._folder.paths) - 1)
    qtbot.waitUntil(lambda: window.canvas.image.path.name == "frame_1.png", timeout=2000)

    window.play_action.trigger()

    assert not window.play_timer.isActive()
    assert window.play_action.iconText() == "Play"


@pytest.mark.parametrize("stop", ["dial", "single"])
def test_navigation_stops_the_slideshow(window: MainWindow, frames: Path, stop: str) -> None:
    """Programmatic stops must halt the timer as well as uncheck Play."""
    window.open_path(frames)
    window.play_action.trigger()
    assert window.play_timer.isActive()

    if stop == "dial":
        window.dial.index_selected.emit(1)
    else:
        single = frames / "single"
        single.mkdir()
        cv2.imwrite(str(single / "only.png"), np.zeros((4, 4), dtype=np.uint8))
        window.open_path(single)

    assert not window.play_action.isChecked()
    assert not window.play_timer.isActive()
    assert window.play_action.iconText() == "Play"


def test_undecodable_frame_reports_in_status_bar(window: MainWindow, frames: Path) -> None:
    (frames / "frame_5.png").write_bytes(b"broken")
    window.open_path(frames / "frame_2.png")

    window.next_action.trigger()

    assert "Could not decode" in window.statusBar().currentMessage()
    assert window.canvas.image.path.name == "frame_2.png"


def test_main_prints_version(capsys) -> None:
    with pytest.raises(SystemExit):
        main(["--version"])

    assert capsys.readouterr().out.startswith("pixel-viewer 0.")


def test_main_rejects_missing_path(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main([str(tmp_path / "missing.png")])


# ==================================== Export ================================= #
def test_export_stays_disabled_until_a_folder_is_open(window: MainWindow, frames: Path) -> None:
    menus = [action.menu() for action in window.menuBar().actions() if action.menu() is not None]

    toolbar = window.findChild(QToolBar, "main_toolbar")

    assert toolbar is not None
    assert window.export_action in toolbar.actions()
    assert not window.export_action.isEnabled()
    assert any(window.export_action in menu.actions() for menu in menus)

    window.open_path(frames)

    assert window.export_action.isEnabled()


def test_export_dialog_defaults_to_every_frame(window: MainWindow, frames: Path) -> None:
    window.open_path(frames)
    dialog = ExportDialog(window._folder.paths, window._folder.folder, window)

    settings = dialog.settings()

    assert [path.name for path in settings.paths] == ["frame_1.png", "frame_2.png", "frame_10.png"]
    assert settings.fps == 10
    assert settings.gif_path == frames / f"{frames.name}.gif"
    assert settings.video_path == frames / f"{frames.name}.mp4"
    assert "frame_1.png through frame_10.png" in dialog.summary_label.text()


def test_export_dialog_range_is_clamped_and_a_format_is_required(window: MainWindow, frames: Path) -> None:
    window.open_path(frames)
    dialog = ExportDialog(window._folder.paths, window._folder.folder, window)
    dialog.to_spin.setValue(1)

    assert [path.name for path in dialog.settings().paths] == ["frame_1.png"]

    dialog.gif_box.setChecked(False)
    dialog.video_box.setChecked(False)
    dialog.accept()

    assert dialog.result() != QDialog.DialogCode.Accepted
    assert "GIF" in dialog.preview_label.text()


def test_export_asks_before_replacing_a_file(window: MainWindow, frames: Path, mocker) -> None:
    window.open_path(frames)
    existing = frames / f"{frames.name}.gif"
    existing.write_bytes(b"old")

    def fake_exec(self: ExportDialog) -> QDialog.DialogCode:
        self.video_box.setChecked(False)
        return QDialog.DialogCode.Accepted

    mocker.patch.object(ExportDialog, "exec", fake_exec)
    question = mocker.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No)

    window.export_action.trigger()

    question.assert_called_once()
    assert existing.name in question.call_args.args[2]
    assert existing.read_bytes() == b"old"
    assert window.export_action.isEnabled()


def test_export_animation_writes_the_chosen_frames(window: MainWindow, frames: Path, qtbot, mocker) -> None:
    window.open_path(frames)
    gif = frames / "seq.gif"
    video = frames / "seq.mp4"

    def fake_exec(self: ExportDialog) -> QDialog.DialogCode:
        self.path_edit.setText(str(frames / "seq"))
        self.to_spin.setValue(2)
        self.fps_spin.setValue(5)
        return QDialog.DialogCode.Accepted

    mocker.patch.object(ExportDialog, "exec", fake_exec)
    warning = mocker.patch.object(QMessageBox, "warning")

    window.export_action.trigger()
    qtbot.waitUntil(lambda: gif.exists() and video.exists() and window.export_action.isEnabled(), timeout=20000)

    assert warning.call_count == 0
    assert "seq.gif" in window.statusBar().currentMessage()
    assert "seq.mp4" in window.statusBar().currentMessage()
    with Image.open(gif) as image:
        assert image.n_frames == 2
        assert image.size == (400, 300)
        image.seek(0)
        assert image.info["duration"] == 200
    capture = cv2.VideoCapture(str(video))
    assert capture.get(cv2.CAP_PROP_FRAME_COUNT) == 2
    assert capture.get(cv2.CAP_PROP_FPS) == pytest.approx(5)
    capture.release()


def _draw_box(window: MainWindow, x: int) -> None:
    """Draws a small box at a known horizontal position on the image."""
    start = window.canvas.image_to_screen(QPointF(x, 40)).toPoint()
    end = window.canvas.image_to_screen(QPointF(x + 60, 130)).toPoint()
    QTest.mousePress(window.canvas, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseRelease(window.canvas, Qt.MouseButton.LeftButton, pos=end)


def test_crop_shortcuts_and_playback(window: MainWindow, frames: Path, qtbot) -> None:
    """Crop and playback are mutually exclusive; editing shortcuts affect only the selection."""
    assert not window.crop_action.isEnabled()
    window.open_path(frames)
    window.play_action.trigger()
    qtbot.waitUntil(window.isActiveWindow)
    qtbot.keyClick(window.canvas, Qt.Key.Key_B)
    assert window.crop_action.isChecked()
    assert not window.play_timer.isActive()
    assert not window.save_crops_action.isEnabled()
    _draw_box(window, 20)
    assert window.save_crops_action.isEnabled()
    qtbot.keyClick(window.canvas, Qt.Key.Key_Backspace)
    assert not window.canvas.crop_boxes
    qtbot.keyClick(window.canvas, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert len(window.canvas.crop_boxes) == 1
    qtbot.keyClick(window.canvas, Qt.Key.Key_Escape)
    assert not window.crop_action.isChecked()
    window.crop_action.trigger()
    window.play_action.trigger()
    assert not window.crop_action.isChecked()
    assert window.play_timer.isActive()


def test_crop_save_uses_current_still_and_original_channels(window: MainWindow, frames: Path) -> None:
    """Save both boxes through the nonblocking picker after switching away and back."""
    window.open_path(frames)
    window.crop_action.trigger()
    _draw_box(window, 20)
    _draw_box(window, 200)
    boxes = window.canvas.crop_boxes
    assert len(boxes) == 2
    window.next_action.trigger()
    assert not window.canvas.crop_boxes
    assert not window.save_crops_action.isEnabled()
    window.previous_action.trigger()
    assert window.canvas.crop_boxes == boxes
    window.gray_action.trigger()
    window.save_crops_action.trigger()
    dialog = window.findChild(QFileDialog)
    assert dialog is not None and dialog.isVisible()
    output = frames / "crops"
    output.mkdir()
    dialog.fileSelected.emit(str(output))
    assert "Saved 2" in window.statusBar().currentMessage()
    for index, (x0, y0, x1, y1) in enumerate(boxes, 1):
        raw = cv2.imread(str(output / f"frame_1_crop_{index:03d}.png"), cv2.IMREAD_UNCHANGED)
        assert raw is not None and raw.shape == (y1 - y0, x1 - x0, 3)
        assert tuple(raw[0, 0]) == (0, 1, 0)


def test_crop_error_keeps_boxes_for_retry(window: MainWindow, frames: Path, qtbot) -> None:
    """The save shortcut opens a picker and a missing source does not destroy the selection."""
    window.open_path(frames)
    window.crop_action.trigger()
    _draw_box(window, 25)
    (frames / "frame_1.png").unlink()
    qtbot.waitUntil(window.isActiveWindow)
    qtbot.keyClick(window.canvas, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    dialog = window.findChild(QFileDialog)
    assert dialog is not None
    dialog.fileSelected.emit(str(frames))
    warning = window.findChild(QMessageBox)
    assert warning is not None and "Could not decode" in warning.text()
    assert window.canvas.crop_boxes and not list(frames.glob("*_crop_*"))


def test_cancel_crop_save_and_failed_navigation(window: MainWindow, frames: Path) -> None:
    """Do not write on cancel or allow stale crops to be saved under a different path."""
    (frames / "frame_3.png").write_bytes(b"broken")
    window.open_path(frames / "frame_2.png")
    window.crop_action.trigger()
    _draw_box(window, 50)
    window.save_crops_action.trigger()
    dialog = window.findChild(QFileDialog)
    assert dialog is not None
    dialog.reject()
    assert window.canvas.crop_boxes and not list(frames.glob("*_crop_*"))
    window.next_action.trigger()
    assert not window.crop_action.isEnabled()
    assert not window.save_crops_action.isEnabled()
    _write_gif(frames / "clip.gif")
    window.open_path(frames / "clip.gif")
    assert not window.crop_action.isEnabled()
    assert not window.canvas.crop_boxes


def test_shortcuts_include_export(window: MainWindow, mocker) -> None:
    captured: dict[str, str] = {}

    def fake_exec(self: QMessageBox) -> int:
        captured["text"] = self.text()
        return 0

    mocker.patch.object(QMessageBox, "exec", fake_exec)

    window.show_shortcuts()

    assert "Export a GIF or video" in captured["text"]
    assert "Save crops" in captured["text"]


def _write_gif(path: Path) -> None:
    """A three-frame GIF of red, green, then blue."""
    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
    frames = [Image.new("RGB", (40, 30), color) for color in colors]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=[400, 400, 400], loop=0, disposal=2)


def test_gif_pauses_keeps_zoom_and_shows_a_timeline(window: MainWindow, tmp_path: Path, qtbot) -> None:
    _write_gif(tmp_path / "clip.gif")
    still = np.zeros((30, 40, 3), dtype=np.uint8)
    still[:, :, 2] = np.arange(40, dtype=np.uint8)
    cv2.imwrite(str(tmp_path / "still.png"), still)

    window.open_path(tmp_path / "still.png")

    assert not window.clip_bar.isVisible()
    assert window.export_action.isEnabled()

    window.previous_action.trigger()

    assert window.canvas.image.path.name == "clip.gif"
    assert window.clip_bar.isVisible()
    assert window.clip_bar.play_button.text() == "Pause"
    assert window.mode_label.text() == "GIF · Original"
    assert window.clip_bar.elapsed_label.text() == "0:00.0"
    assert window.clip_bar.duration_label.text() == "0:01.2"
    assert window.clip_bar.frame_label.text() == "1 / 3"

    window.space_action.trigger()

    assert window.clip_bar.play_button.text() == "Play"
    assert not window._clip_timer.isActive()

    window.canvas.zoom_by_steps(6)
    zoom = window.canvas.zoom
    assert zoom > 1
    qtbot.waitUntil(lambda: window._clip is not None and window._clip.has_frame(1))
    window._advance_clip()

    assert window.canvas.zoom == zoom
    assert window.canvas.image.values.shape == (30, 40, 3)
    assert window.clip_bar.frame_label.text() == "2 / 3"

    window.clip_bar.slider.setValue(2)

    def sought_blue_frame() -> bool:
        return (
            window._clip is not None
            and window._clip.index == 2
            and not window._clip_timer.isActive()
            and int(window.canvas.image.values[0, 0, 0]) == 255
            and window.clip_bar.elapsed_label.text() == "0:00.8"
        )

    qtbot.waitUntil(sought_blue_frame)

    window.next_action.trigger()

    assert not window.clip_bar.isVisible()
    assert window.canvas.image.path.name == "still.png"
    assert window.mode_label.text() == "Original"


def test_export_stays_disabled_for_a_folder_of_only_clips(window: MainWindow, tmp_path: Path) -> None:
    _write_gif(tmp_path / "clip.gif")

    window.open_path(tmp_path)

    assert window.clip_bar.isVisible()
    assert not window.export_action.isEnabled()


def test_space_still_plays_through_still_images(window: MainWindow, frames: Path) -> None:
    window.open_path(frames)

    window.space_action.trigger()

    assert window.play_action.isChecked()
    assert window.play_timer.isActive()


def test_wasd_reaches_canvas_through_window(window: MainWindow, frames: Path, qtbot) -> None:
    window.open_path(frames)
    window.canvas.zoom_by_steps(3)
    before = window.canvas.screen_to_image(QPointF(0, 0))

    qtbot.keyClick(window.canvas, Qt.Key.Key_S)

    assert window.canvas.screen_to_image(QPointF(0, 0)).y() > before.y()


# ============================ Precision Inspection =========================== #
def test_inspector_toggles_updates_display_and_tracks_roi(window: MainWindow, frames: Path) -> None:
    window.open_path(frames)

    assert not window.inspector.isVisible()
    window.inspector_action.trigger()
    assert window.inspector.isVisible()

    # Channel isolation via inspector updates canvas and status bar
    window.inspector.channel_combo.setCurrentIndex(2)  # Red
    assert window.canvas.channel == "r"
    assert window.mode_label.text() == "Red"
    assert window.red_action.isChecked()

    # Pinning hovered pixel via P action works and reports in status bar
    window.canvas.cursor_moved.emit((10, 20))
    window.pin_pixel_action.trigger()
    assert window.inspector.pinned_count == 1
    assert "Pinned (10, 20)" in window.statusBar().currentMessage()

    # Jump to pixel centers and zooms canvas
    window.inspector.jump_x.setValue(120)
    window.inspector.jump_y.setValue(80)
    window.inspector.jump_button.click()
    assert window.canvas.zoom >= 8.0

    # Drawing a crop box updates ROI statistics in the inspector
    window.crop_action.trigger()
    _draw_box(window, 30)
    assert "SELECTED BOX" in window.inspector._roi_heading.text()


def test_ruler_and_crop_are_mutually_exclusive_and_escape_clears(window: MainWindow, frames: Path, qtbot) -> None:
    window.open_path(frames)
    window.crop_action.trigger()
    assert window.crop_action.isChecked()

    window.ruler_action.trigger()
    assert window.ruler_action.isChecked()
    assert not window.crop_action.isChecked()

    p0 = window.canvas.image_to_screen(QPointF(10, 10)).toPoint()
    p1 = window.canvas.image_to_screen(QPointF(40, 50)).toPoint()
    QTest.mousePress(window.canvas, Qt.MouseButton.LeftButton, pos=p0)
    QTest.mouseRelease(window.canvas, Qt.MouseButton.LeftButton, pos=p1)
    assert window.canvas.ruler_points is not None
    assert "Ruler:" in window.statusBar().currentMessage()

    # First Esc clears the ruler; second Esc exits ruler mode
    window.escape_crop_action.trigger()
    assert window.canvas.ruler_points is None
    assert window.ruler_action.isChecked()
    window.escape_crop_action.trigger()
    assert not window.ruler_action.isChecked()


def test_mask_display_override_and_alpha_channel_menu(window: MainWindow, tmp_path: Path) -> None:
    mask = np.zeros((32, 32), dtype=np.uint8)
    mask[8:16, 8:16] = 2
    cv2.imwrite(str(tmp_path / "mask.png"), mask)

    rgba = np.zeros((32, 32, 4), dtype=np.uint8)
    rgba[:, :, 2] = 200
    rgba[:, :, 3] = 128
    cv2.imwrite(str(tmp_path / "rgba.png"), rgba)

    window.open_path(tmp_path / "mask.png")
    assert window.mode_label.text() == "Label mask"
    assert not window.alpha_action.isEnabled()

    window.mask_gray_action.trigger()
    assert window.canvas.mask_mode == "gray"
    assert window.mode_label.text() == "Original"

    window.open_path(tmp_path / "rgba.png")
    assert window.alpha_action.isEnabled()
    window.alpha_action.trigger()
    assert window.canvas.channel == "a"
    assert window.mode_label.text() == "Alpha"


def test_shortcuts_include_precision_inspection_tools(window: MainWindow, mocker) -> None:
    captured: dict[str, str] = {}

    def fake_exec(self: QMessageBox) -> int:
        captured["text"] = self.text()
        return 0

    mocker.patch.object(QMessageBox, "exec", fake_exec)
    window.show_shortcuts()

    assert "Toggle Precision Inspector panel" in captured["text"]
    assert "Toggle pixel ruler" in captured["text"]
    assert "Pin hovered pixel" in captured["text"]
    assert "Toggle dataset folder browser" in captured["text"]


# ============================= Dataset Browser =============================== #
def test_dataset_browser_clears_stale_image_and_returns_focus_to_canvas(
    window: MainWindow, frames: Path, tmp_path: Path
) -> None:
    """Opening a subfolder-only dataset clears stale state; picking a subfolder restores canvas focus."""
    window.open_path(frames)
    assert window.canvas.image is not None
    assert window.dial.isVisible()

    dataset = tmp_path / "dataset"
    cam_a = dataset / "run_1" / "images"
    cam_b = dataset / "run_1" / "masks"
    cam_a.mkdir(parents=True)
    cam_b.mkdir(parents=True)
    cv2.imwrite(str(cam_a / "0001.png"), np.zeros((16, 16, 3), dtype=np.uint8))
    cv2.imwrite(str(cam_b / "0001.png"), np.zeros((16, 16), dtype=np.uint8))

    assert window.open_path(dataset)
    assert window.browser.isVisible()
    assert window.folders_action.isChecked()
    assert window.canvas.image is None
    assert not window.dial.isVisible()
    assert window.empty_state.isVisible()

    # Expand parent and click leaf folder
    run_item = window.browser.tree.topLevelItem(0)
    assert run_item is not None
    window.browser.tree.itemClicked.emit(run_item, 0)
    assert run_item.isExpanded()
    leaf = run_item.child(0)
    assert leaf is not None
    window.browser.tree.itemClicked.emit(leaf, 0)

    assert window.canvas.image is not None
    assert window.canvas.image.path.parent == cam_a.resolve()
    assert window.dial.isVisible()
    assert window.canvas.hasFocus()

    # Toggling F hides and shows the folder panel
    window.folders_action.trigger()
    assert not window.browser.isVisible()
    window.folders_action.trigger()
    assert window.browser.isVisible()

    # Up button moves root up without dropping the current image
    window.browser.up_button.click()
    assert window.browser.root == dataset.resolve().parent
    assert window.canvas.image is not None
