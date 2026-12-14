"""Tests for the canvas view model: zoom levels, anchoring, clamping, and painting."""

# Standard Library
from collections.abc import Callable
from pathlib import Path

# Third-party
import cv2
import numpy as np
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest

# Local
from pixel_viewer.canvas import PixelCanvas
from pixel_viewer.images import LoadedImage, load_image

CANVAS_SIZE = (800, 600)


# ================================== Fixtures ================================= #
@pytest.fixture
def canvas(qtbot) -> PixelCanvas:
    """An 800×600 canvas with no image."""
    widget = PixelCanvas()
    qtbot.addWidget(widget)
    widget.resize(*CANVAS_SIZE)
    return widget


@pytest.fixture
def make_image(tmp_path: Path) -> Callable[[np.ndarray], LoadedImage]:
    """Writes an array to a PNG and loads it back the way the app does."""

    def make(pixels: np.ndarray) -> LoadedImage:
        path = tmp_path / f"image_{len(list(tmp_path.iterdir()))}.png"
        cv2.imwrite(str(path), pixels)
        return load_image(path)

    return make


def color_image(width: int, height: int) -> np.ndarray:
    """A BGR gradient, so neighbouring pixels differ."""
    pixels = np.zeros((height, width, 3), dtype=np.uint8)
    pixels[:, :, 0] = np.arange(width, dtype=np.uint32)[None, :] % 256
    pixels[:, :, 2] = np.arange(height, dtype=np.uint32)[:, None] % 256
    return pixels


def wheel_event(position: QPointF, delta_y: int) -> QWheelEvent:
    """A mouse-wheel event at ``position`` with a vertical angle delta."""
    return QWheelEvent(
        position,
        position,
        QPoint(),
        QPoint(0, delta_y),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )


# ================================== View state =============================== #
def test_new_image_fits_and_centres(canvas: PixelCanvas, make_image) -> None:
    canvas.set_image(make_image(color_image(400, 300)))

    assert canvas.is_fit
    assert canvas.zoom == pytest.approx(2.0)
    assert canvas.screen_to_image(QPointF(400, 300)) == QPointF(200, 150)


def test_zoom_keeps_point_under_anchor(canvas: PixelCanvas, make_image) -> None:
    canvas.set_image(make_image(color_image(800, 600)))
    anchor = QPointF(123, 321)
    before = canvas.screen_to_image(anchor)

    canvas.zoom_by_steps(3, anchor)

    after = canvas.screen_to_image(anchor)
    assert canvas.zoom == 4
    assert abs(after.x() - before.x()) <= 0.5 / canvas.zoom
    assert abs(after.y() - before.y()) <= 0.5 / canvas.zoom


def test_zoom_out_returns_to_fit(canvas: PixelCanvas, make_image) -> None:
    canvas.set_image(make_image(color_image(1600, 1200)))
    canvas.zoom_by_steps(2)

    canvas.zoom_by_steps(-10)

    assert canvas.is_fit
    assert canvas.zoom == pytest.approx(0.5)


def test_pan_is_clamped_to_image(canvas: PixelCanvas, make_image) -> None:
    canvas.set_image(make_image(color_image(800, 600)))
    canvas.zoom_by_steps(1)

    for _ in range(20):
        canvas.pan_by_fraction(-1, -1)

    assert canvas.pixel_at(QPointF(0, 0)) == (0, 0)


def test_pixel_at_outside_image_is_none(canvas: PixelCanvas, make_image) -> None:
    canvas.set_image(make_image(color_image(400, 400)))

    assert canvas.pixel_at(QPointF(10, 300)) is None
    assert canvas.pixel_at(QPointF(401, 301)) == (200, 200)


def test_keep_view_preserves_zoom_and_centre(canvas: PixelCanvas, make_image) -> None:
    canvas.set_image(make_image(color_image(800, 600)))
    canvas.zoom_by_steps(4, QPointF(100, 100))
    zoom, centre = canvas.zoom, canvas.screen_to_image(QPointF(400, 300))

    canvas.set_image(make_image(color_image(800, 600)), keep_view=True)

    assert canvas.zoom == zoom
    assert canvas.screen_to_image(QPointF(400, 300)) == centre

    canvas.set_image(make_image(color_image(800, 600)))
    assert canvas.is_fit


def test_single_channel_images_are_always_gray(canvas: PixelCanvas, make_image) -> None:
    canvas.set_image(make_image(np.array([[0, 7], [13, 0]], dtype=np.uint8)))

    canvas.set_gray(False)

    assert canvas.is_gray


def test_find_object_zooms_to_content(canvas: PixelCanvas, make_image) -> None:
    pixels = np.zeros((600, 800, 3), dtype=np.uint8)
    pixels[200:260, 300:400] = 200
    canvas.set_image(make_image(pixels))

    canvas.find_object()

    assert canvas.zoom == 8
    assert canvas.screen_to_image(QPointF(400, 300)) == QPointF(350, 230)


def test_find_object_on_empty_image_keeps_view(canvas: PixelCanvas, make_image) -> None:
    canvas.set_image(make_image(np.zeros((60, 80, 3), dtype=np.uint8)))

    canvas.find_object()

    assert canvas.is_fit


# ==================================== Input ================================== #
def test_wheel_accumulates_partial_deltas(canvas: PixelCanvas, make_image) -> None:
    canvas.set_image(make_image(color_image(800, 600)))
    centre = QPointF(400, 300)

    canvas.wheelEvent(wheel_event(centre, 60))
    assert canvas.is_fit
    canvas.wheelEvent(wheel_event(centre, 60))
    assert canvas.zoom == 2
    canvas.wheelEvent(wheel_event(centre, -120))
    assert canvas.is_fit


def test_wasd_pans(canvas: PixelCanvas, make_image, qtbot) -> None:
    canvas.set_image(make_image(color_image(800, 600)))
    canvas.zoom_by_steps(3)
    before = canvas.screen_to_image(QPointF(400, 300))

    qtbot.keyClick(canvas, Qt.Key.Key_D)

    after = canvas.screen_to_image(QPointF(400, 300))
    assert after.x() == pytest.approx(before.x() + 0.25 * 800 / canvas.zoom)
    assert after.y() == before.y()


# ==================================== Crops ================================== #
def _drag(canvas: PixelCanvas, start: QPoint, end: QPoint, *, shift: bool = False) -> None:
    """Exercise a complete pointer gesture in widget coordinates."""
    modifier = Qt.KeyboardModifier.ShiftModifier if shift else Qt.KeyboardModifier.NoModifier
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, modifier, start)
    QTest.mouseMove(canvas, end)
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, modifier, end)


def test_crops_clip_reverse_drags_and_ignore_clicks(canvas: PixelCanvas, make_image) -> None:
    """Map the letterboxed 1.5× view to whole, end-exclusive pixel bounds."""
    canvas.set_image(make_image(color_image(400, 400)))
    canvas.set_crop_mode(True)
    _drag(canvas, QPoint(40, 50), QPoint(150, 90))
    _drag(canvas, QPoint(130, 30), QPoint(130, 30))
    assert canvas.crop_boxes == ()

    _drag(canvas, QPoint(250, 150), QPoint(50, -10))
    _drag(canvas, QPoint(697, 597), QPoint(698, 598))
    assert canvas.crop_boxes == ((0, 0, 100, 100), (398, 398, 399, 399))


def test_nested_crops_move_resize_and_undo(canvas: PixelCanvas, make_image) -> None:
    """Editing a nested box leaves its parent unchanged and respects image edges."""
    canvas.set_image(make_image(color_image(800, 600)))
    canvas.set_crop_mode(True)
    _drag(canvas, QPoint(10, 10), QPoint(210, 210))
    _drag(canvas, QPoint(50, 50), QPoint(100, 100), shift=True)
    assert canvas.crop_boxes == ((10, 10, 210, 210), (50, 50, 100, 100))
    _drag(canvas, QPoint(100, 100), QPoint(120, 140))
    assert canvas.crop_boxes[1] == (50, 50, 120, 140)
    _drag(canvas, QPoint(80, 80), QPoint(795, 590))
    assert canvas.crop_boxes[1] == (730, 510, 800, 600)
    canvas.delete_crop()
    assert canvas.crop_boxes == ((10, 10, 210, 210),)
    canvas.undo_crop()
    canvas.undo_crop()
    assert canvas.crop_boxes[1] == (50, 50, 120, 140)


def test_crop_resize_keeps_grab_offset(canvas: PixelCanvas, make_image) -> None:
    """Grabbing off-center does not move the perpendicular edge at a reduced zoom."""
    canvas.set_image(make_image(color_image(1600, 1200)))
    canvas.set_crop_mode(True)
    _drag(canvas, QPoint(50, 50), QPoint(100, 100))
    _drag(canvas, QPoint(97, 97), QPoint(98, 97))
    assert canvas.crop_boxes == ((100, 100, 202, 200),)


@pytest.mark.parametrize("navigate", [True, False])
def test_replacing_image_discards_stale_crops(canvas: PixelCanvas, make_image, navigate: bool) -> None:
    """Reopening a changed source must not restore out-of-bounds selections."""
    original = make_image(color_image(800, 600))
    canvas.set_image(original)
    canvas.set_crop_mode(True)
    _drag(canvas, QPoint(600, 400), QPoint(700, 500))
    if navigate:
        canvas.set_image(make_image(color_image(800, 600)))
    cv2.imwrite(str(original.path), color_image(100, 100))
    canvas.set_image(load_image(original.path))
    assert not canvas.crop_boxes
    assert not canvas.can_undo_crop


def test_can_move_a_tiny_crop_by_its_center(canvas: PixelCanvas, make_image) -> None:
    """Corner targets should not swallow the entire interior of a small box."""
    canvas.set_image(make_image(color_image(800, 600)))
    canvas.set_crop_mode(True)
    _drag(canvas, QPoint(10, 10), QPoint(14, 14))
    _drag(canvas, QPoint(12, 12), QPoint(40, 60))
    assert canvas.crop_boxes == ((38, 58, 42, 62),)


def test_crop_preview_cancel_and_normal_panning(canvas: PixelCanvas, make_image) -> None:
    """A cancelled drag does not commit, even when the button is later released."""
    canvas.set_image(make_image(color_image(800, 600)))
    canvas.zoom_by_steps(1)
    canvas.set_crop_mode(True)
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=QPoint(200, 100))
    QTest.mouseMove(canvas, QPoint(400, 300))
    assert canvas.crop_boxes == ((300, 200, 400, 300),)
    canvas.cancel_crop_drag()
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=QPoint(400, 300))
    assert not canvas.crop_boxes
    canvas.set_crop_mode(False)
    _drag(canvas, QPoint(400, 300), QPoint(360, 300))
    assert canvas.pixel_at(QPointF(400, 300)) == (420, 300)


def test_crop_overlay_tracks_view(canvas: PixelCanvas, make_image) -> None:
    """The rendered box follows the same pixel after a zoom, pan and resize."""
    canvas.set_image(make_image(color_image(800, 600)))
    canvas.set_crop_mode(True)
    _drag(canvas, QPoint(320, 250), QPoint(480, 350))
    canvas.zoom_by_steps(1)
    canvas.pan_by_fraction(0.1, 0)
    canvas.resize(700, 500)
    point = canvas.image_to_screen(QPointF(320, 300))
    frame = canvas.grab().toImage()
    sample = (point * frame.devicePixelRatio()).toPoint()
    canvas.set_crop_mode(False)
    assert frame.pixelColor(sample) != canvas.grab().toImage().pixelColor(sample)
    assert canvas.crop_boxes == ((320, 250, 480, 350),)


# =================================== Painting ================================ #
@pytest.mark.parametrize("gray", [False, True])
def test_paints_values_when_zoomed(canvas: PixelCanvas, make_image, gray: bool) -> None:
    canvas.set_image(make_image(color_image(64, 48)))
    canvas.set_gray(gray)
    canvas.zoom_by_steps(20)

    frame = canvas.grab().toImage()

    assert canvas.zoom == 128
    assert not frame.isNull()
    assert canvas._glyph_cache


def test_paints_placeholder_without_image(canvas: PixelCanvas) -> None:
    assert not canvas.grab().isNull()


# ============================= Inspection & Ruler ============================ #
def test_channel_isolation_and_display_range_update_rendered_pixels(canvas: PixelCanvas, make_image) -> None:
    """Switching to Red or manual range changes the rendered canvas without mutating source values."""
    pixels = np.zeros((100, 100, 3), dtype=np.uint8)
    pixels[:, :] = (10, 40, 200)  # BGR
    canvas.set_image(make_image(pixels))

    rgb_frame = canvas.grab().toImage()
    center = QPoint(400, 300)
    rgb_pixel = rgb_frame.pixelColor(center)
    assert (rgb_pixel.red(), rgb_pixel.green(), rgb_pixel.blue()) == (200, 40, 10)

    canvas.set_display_options(channel="r")
    red_frame = canvas.grab().toImage()
    red_pixel = red_frame.pixelColor(center)
    assert (red_pixel.red(), red_pixel.green(), red_pixel.blue()) == (200, 200, 200)

    canvas.set_display_options(channel="r", range_mode="manual", vmin=100.0, vmax=200.0)
    stretched = canvas.grab().toImage().pixelColor(center)
    assert stretched.red() == 255
    assert canvas.image is not None
    assert tuple(int(c) for c in canvas.image.values[50, 50]) == (10, 40, 200)


def test_center_on_moves_view_to_pixel_and_respects_min_zoom(canvas: PixelCanvas, make_image) -> None:
    canvas.set_image(make_image(color_image(800, 600)))

    canvas.center_on(120, 80, min_zoom=8)

    assert canvas.zoom >= 8
    assert canvas.pixel_at(QPointF(400, 300)) == (120, 80)


def test_pixel_ruler_measures_and_paints(canvas: PixelCanvas, make_image) -> None:
    canvas.set_image(make_image(color_image(800, 600)))
    canvas.set_ruler_mode(True)

    _drag(canvas, QPoint(100, 100), QPoint(130, 140))

    assert canvas.ruler_points == ((100, 100), (130, 140))
    with_ruler = canvas.grab().toImage()
    canvas.clear_ruler()
    assert canvas.ruler_points is None
    without_ruler = canvas.grab().toImage()
    assert with_ruler != without_ruler
