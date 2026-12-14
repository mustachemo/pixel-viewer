"""Tests for pixel sampling, color conversions, ROI statistics, and the inspector panel."""

# Standard Library
import json
from pathlib import Path

# Third-party
import numpy as np
import pytest

# Local
from pixel_viewer.images import loaded_from_array
from pixel_viewer.inspector import InspectorPanel, compute_region_stats, sample_pixel


# ================================= Pixel Sample ============================== #
def test_sample_pixel_color_rgba_formats() -> None:
    """Sampling a color RGBA pixel returns exact RGB, BGR, alpha, normalized, HEX, HSV, LAB, and snippets."""
    rgba = np.zeros((10, 20, 4), dtype=np.uint8)
    # BGR = (0, 0, 255) -> pure red RGB (255, 0, 0), alpha = 128
    rgba[3, 5] = (0, 0, 255, 128)
    image = loaded_from_array(Path("color.png"), rgba)

    sample = sample_pixel(image, 5, 3)

    assert (sample.x, sample.y) == (5, 3)
    assert sample.u == pytest.approx(5 / 20)
    assert sample.v == pytest.approx(3 / 10)
    assert sample.rgb == (255.0, 0.0, 0.0)
    assert sample.bgr == (0.0, 0.0, 255.0)
    assert sample.alpha == 128.0
    assert sample.hex_color == "#FF000080"
    assert sample.hsv[0] == pytest.approx(0.0, abs=1.0)
    assert sample.hsv[1] == pytest.approx(100.0, abs=1.0)
    assert sample.hsv[2] == pytest.approx(100.0, abs=1.0)
    assert sample.lab[0] == pytest.approx(53.2, abs=1.5)
    assert "image[3, 5]" in sample.python_snippet()
    parsed = json.loads(sample.json_snippet())
    assert parsed["rgb"] == [255, 0, 0]
    assert parsed["alpha"] == 128


def test_sample_pixel_single_channel_mask() -> None:
    ids = np.array([[0, 7], [13, 0]], dtype=np.uint8)
    image = loaded_from_array(Path("mask.png"), ids)

    sample = sample_pixel(image, 1, 0)

    assert sample.is_single_channel
    assert sample.is_label_mask
    assert sample.gray == 7.0
    assert sample.rgb is None
    assert "image[0, 1]" in sample.python_snippet()


# =============================== Region Stats ================================ #
def test_compute_region_stats_for_box_and_counts() -> None:
    """ROI stats compute exact geometry, per-channel moments, histogram, and special counts."""
    pixels = np.zeros((10, 10, 3), dtype=np.uint8)
    pixels[2:6, 1:5] = (10, 100, 255)  # BGR -> R=255 (saturated), G=100, B=10
    pixels[2, 1] = (0, 0, 0)
    image = loaded_from_array(Path("roi.png"), pixels)

    stats = compute_region_stats(image, (1, 2, 5, 6))

    assert (stats.width, stats.height, stats.area) == (4, 4, 16)
    assert stats.aspect_ratio == pytest.approx(1.0)
    assert stats.numpy_slice() == "roi = image[2:6, 1:5]"
    assert [ch.name for ch in stats.channels] == ["R", "G", "B"]
    red = stats.channels[0]
    assert red.minimum == 0.0
    assert red.maximum == 255.0
    assert red.mean == pytest.approx(15 * 255 / 16)
    assert red.median == 255.0
    assert int(red.histogram.sum()) == 16
    assert stats.zero_count == 1
    assert stats.saturated_count == 15
    assert stats.nan_count == 0
    assert stats.inf_count == 0


def test_compute_region_stats_float_nan_and_inf() -> None:
    raw = np.array([[0.0, np.nan], [np.inf, 1.0]], dtype=np.float32)
    image = loaded_from_array(Path("depth.tif"), raw, detect_mask=False)

    stats = compute_region_stats(image)

    assert stats.nan_count == 1
    assert stats.inf_count == 1
    assert stats.channels[0].minimum == 0.0
    assert stats.channels[0].maximum == 1.0


def test_compute_region_stats_mask_unique_values() -> None:
    ids = np.array([[0, 0, 7], [7, 7, 13]], dtype=np.uint8)
    image = loaded_from_array(Path("mask.png"), ids)

    stats = compute_region_stats(image)

    assert stats.unique_count == 3
    assert stats.top_values[:2] == ((7, 3), (0, 2))


# ============================== Inspector Panel ============================== #
def test_inspector_panel_updates_and_emits_signals(qtbot) -> None:
    panel = InspectorPanel()
    qtbot.addWidget(panel)
    panel.show()

    rgba = np.zeros((20, 30, 4), dtype=np.uint8)
    rgba[4, 6] = (10, 80, 200, 255)
    image = loaded_from_array(Path("test.png"), rgba)

    panel.set_image(image, box=(2, 2, 12, 10))
    panel.set_cursor((6, 4))

    assert "200" in panel.pixel_summary_text()
    assert "10 × 8" in panel.roi_summary_text()

    panel.pin_current_pixel()
    assert panel.pinned_count == 1

    jumped: list[tuple[int, int]] = []
    panel.jump_requested.connect(lambda x, y: jumped.append((x, y)))
    panel.jump_x.setValue(12)
    panel.jump_y.setValue(7)
    panel.jump_button.click()
    assert jumped == [(12, 7)]

    changes: list[dict[str, object]] = []
    panel.display_changed.connect(changes.append)
    panel.channel_combo.setCurrentIndex(2)  # Red
    assert changes and changes[-1]["channel"] == "r"
