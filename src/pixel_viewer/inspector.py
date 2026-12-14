"""Precision pixel inspector, ROI statistics, histogram, loupe, and display controls."""

# ================================== Imports ================================== #
# Standard Library
import json
from dataclasses import dataclass

# Third-party
import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QImage, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

# Local
from pixel_viewer.images import LoadedImage, dtype_range

# ================================== Constants ================================ #
CHANNEL_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Original (RGB)", "rgb"),
    ("Grayscale", "gray"),
    ("Red", "r"),
    ("Green", "g"),
    ("Blue", "b"),
    ("Alpha", "a"),
)
MASK_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Auto", "auto"),
    ("Force Mask", "mask"),
    ("Force Gray", "gray"),
)
RANGE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Full dtype", "full"),
    ("Auto min–max", "auto"),
    ("Manual", "manual"),
)
LOUPE_SIZES = (5, 9, 15)
HISTOGRAM_BINS = 256
PANEL_WIDTH = 350
HIST_COLORS = {
    "R": QColor(255, 85, 85, 170),
    "G": QColor(75, 225, 110, 170),
    "B": QColor(75, 165, 255, 170),
    "Gray": QColor(230, 179, 37, 210),
    "Mask": QColor(61, 214, 140, 210),
    "A": QColor(185, 195, 215, 150),
}


# ================================= Dataclasses =============================== #
@dataclass(frozen=True)
class PixelSample:
    """All numerical representations of a single image pixel."""

    x: int
    y: int
    u: float
    v: float
    is_single_channel: bool
    is_label_mask: bool
    dtype_name: str
    rgb: tuple[float, float, float] | None
    bgr: tuple[float, float, float] | None
    gray: float
    alpha: float | None
    normalized: tuple[float, ...]
    hex_color: str
    hsv: tuple[float, float, float]
    lab: tuple[float, float, float]

    def python_snippet(self) -> str:
        """Returns a ready-to-paste Python/NumPy comment line for this pixel."""
        if self.rgb is not None:
            values = tuple(_clean_number(v) for v in self.rgb)
            extra = f", A: {_clean_number(self.alpha)}" if self.alpha is not None else ""
            return f"image[{self.y}, {self.x}]  # RGB: {values}{extra}"
        label = "mask" if self.is_label_mask else "gray"
        return f"image[{self.y}, {self.x}]  # {label}: {_clean_number(self.gray)}"

    def json_snippet(self) -> str:
        """Returns a compact JSON object describing this pixel."""
        payload: dict[str, object] = {
            "x": self.x,
            "y": self.y,
            "u": round(self.u, 6),
            "v": round(self.v, 6),
            "dtype": self.dtype_name,
            "hex": self.hex_color,
            "hsv": [round(v, 2) for v in self.hsv],
            "lab": [round(v, 2) for v in self.lab],
        }
        if self.rgb is not None:
            payload["rgb"] = [_clean_number(v) for v in self.rgb]
        else:
            payload["value"] = _clean_number(self.gray)
        if self.alpha is not None:
            payload["alpha"] = _clean_number(self.alpha)
        return json.dumps(payload)


@dataclass(frozen=True)
class ChannelStats:
    """Summary statistics and 256-bin histogram for one channel."""

    name: str
    minimum: float
    maximum: float
    mean: float
    median: float
    std: float
    histogram: np.ndarray


@dataclass(frozen=True)
class RegionStats:
    """Geometry, per-channel statistics, and special-value counts for an image or ROI."""

    box: tuple[int, int, int, int]
    width: int
    height: int
    area: int
    aspect_ratio: float
    channels: tuple[ChannelStats, ...]
    unique_count: int | None
    top_values: tuple[tuple[int, int], ...]
    zero_count: int
    saturated_count: int
    nan_count: int
    inf_count: int

    def numpy_slice(self) -> str:
        """Returns a NumPy slicing expression for this region."""
        x0, y0, x1, y1 = self.box
        return f"roi = image[{y0}:{y1}, {x0}:{x1}]"


# =============================== Calculations ================================ #
def _clean_number(value: float) -> int | float:
    """Formats whole floats as ints and fractional floats cleanly."""
    return int(value) if float(value).is_integer() else round(float(value), 4)


def _fmt(value: float) -> str:
    """Compact numerical string for inspector tables."""
    if float(value).is_integer() and abs(value) < 1e7:
        return str(int(value))
    return f"{value:.4g}"


def sample_pixel(image: LoadedImage, x: int, y: int) -> PixelSample:
    """Reads all color-space and numerical representations of pixel ``(x, y)``."""
    width, height = image.size
    lo, hi = dtype_range(image.values.dtype)
    span = hi - lo if hi > lo else 1.0
    alpha = float(image.alpha[y, x]) if image.alpha is not None else None
    gray = float(image.gray_values[y, x])

    if image.is_single_channel:
        rgb: tuple[float, float, float] | None = None
        bgr: tuple[float, float, float] | None = None
        norm_val = float(np.clip((gray - lo) / span, 0.0, 1.0))
        normalized: tuple[float, ...] = (norm_val,)
        bgr_f32 = np.array([[[norm_val, norm_val, norm_val]]], dtype=np.float32)
    else:
        b_raw, g_raw, r_raw = (float(v) for v in image.values[y, x])
        rgb = (r_raw, g_raw, b_raw)
        bgr = (b_raw, g_raw, r_raw)
        nr, ng, nb = (float(np.clip((c - lo) / span, 0.0, 1.0)) for c in (r_raw, g_raw, b_raw))
        normalized = (nr, ng, nb)
        bgr_f32 = np.array([[[nb, ng, nr]]], dtype=np.float32)

    # * OpenCV float32 BGR → HSV uses H in [0, 360], S and V in [0, 1]; Lab uses L in [0, 100], a/b in [-127, 127].
    hsv_px = cv2.cvtColor(bgr_f32, cv2.COLOR_BGR2HSV)[0, 0]
    lab_px = cv2.cvtColor(bgr_f32, cv2.COLOR_BGR2Lab)[0, 0]
    hsv = (float(hsv_px[0]), float(hsv_px[1]) * 100.0, float(hsv_px[2]) * 100.0)
    lab = (float(lab_px[0]), float(lab_px[1]), float(lab_px[2]))

    r8, g8, b8 = (round(float(bgr_f32[0, 0, idx]) * 255.0) for idx in (2, 1, 0))
    if alpha is not None:
        a_lo, a_hi = dtype_range(image.alpha.dtype) if image.alpha is not None else (0.0, 255.0)
        a8 = round(float(np.clip((alpha - a_lo) / max(a_hi - a_lo, 1.0), 0.0, 1.0)) * 255.0)
        hex_color = f"#{r8:02X}{g8:02X}{b8:02X}{a8:02X}"
    else:
        hex_color = f"#{r8:02X}{g8:02X}{b8:02X}"

    return PixelSample(
        x=x,
        y=y,
        u=x / width,
        v=y / height,
        is_single_channel=image.is_single_channel,
        is_label_mask=image.is_label_mask,
        dtype_name=str(image.values.dtype),
        rgb=rgb,
        bgr=bgr,
        gray=gray,
        alpha=alpha,
        normalized=normalized,
        hex_color=hex_color,
        hsv=hsv,
        lab=lab,
    )


def _channel_stats(name: str, data: np.ndarray, lo: float, hi: float) -> ChannelStats:
    """Computes moments and a 256-bin histogram for one 2D channel array."""
    finite = data[np.isfinite(data)] if data.dtype.kind == "f" else data.ravel()
    if finite.size == 0:
        return ChannelStats(name, 0.0, 0.0, 0.0, 0.0, 0.0, np.zeros(HISTOGRAM_BINS, dtype=np.int64))
    hist_range = (lo, hi) if hi > lo else (float(finite.min()), float(finite.max()) + 1.0)
    histogram, _ = np.histogram(finite, bins=HISTOGRAM_BINS, range=hist_range)
    return ChannelStats(
        name=name,
        minimum=float(finite.min()),
        maximum=float(finite.max()),
        mean=float(finite.mean()),
        median=float(np.median(finite)),
        std=float(finite.std()),
        histogram=histogram,
    )


def compute_region_stats(image: LoadedImage, box: tuple[int, int, int, int] | None = None) -> RegionStats:
    """Computes geometry, channel statistics, histograms, and edge-case counts for ``box`` or the full image."""
    img_w, img_h = image.size
    x0, y0, x1, y1 = box if box is not None else (0, 0, img_w, img_h)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(img_w, x1), min(img_h, y1)
    width, height = max(0, x1 - x0), max(0, y1 - y0)
    area = width * height
    aspect = width / height if height else 0.0
    lo, hi = dtype_range(image.values.dtype)

    region = image.values[y0:y1, x0:x1]
    channels: list[ChannelStats] = []
    if image.is_single_channel:
        label = "Mask" if image.is_label_mask else "Gray"
        channels.append(_channel_stats(label, region, lo, hi))
    else:
        for name, idx in (("R", 2), ("G", 1), ("B", 0)):
            channels.append(_channel_stats(name, region[:, :, idx], lo, hi))
    if image.alpha is not None:
        a_lo, a_hi = dtype_range(image.alpha.dtype)
        channels.append(_channel_stats("A", image.alpha[y0:y1, x0:x1], a_lo, a_hi))

    if region.dtype.kind == "f":
        nan_count = int(np.isnan(region).sum())
        inf_count = int(np.isinf(region).sum())
        finite_mask = np.isfinite(region)
        zero_count = int((region[finite_mask] == 0).sum())
        saturated_count = int((region[finite_mask] >= hi).sum())
    else:
        nan_count = 0
        inf_count = 0
        if region.ndim == 3:
            zero_count = int((region == 0).all(axis=2).sum())
            saturated_count = int((region >= hi).any(axis=2).sum())
        else:
            zero_count = int((region == 0).sum())
            saturated_count = int((region >= hi).sum())

    unique_count: int | None = None
    top_values: tuple[tuple[int, int], ...] = ()
    if image.is_single_channel and region.dtype.kind == "u" and area > 0:
        counts = np.bincount(region.ravel())
        nonzero = np.flatnonzero(counts)
        unique_count = int(nonzero.size)
        order = nonzero[np.argsort(-counts[nonzero])[:5]]
        top_values = tuple((int(val), int(counts[val])) for val in order)

    return RegionStats(
        box=(x0, y0, x1, y1),
        width=width,
        height=height,
        area=area,
        aspect_ratio=aspect,
        channels=tuple(channels),
        unique_count=unique_count,
        top_values=top_values,
        zero_count=zero_count,
        saturated_count=saturated_count,
        nan_count=nan_count,
        inf_count=inf_count,
    )


# ============================== Custom Widgets =============================== #
class LoupeWidget(QWidget):
    """Magnified N×N pixel neighborhood around the cursor with a highlighted center cell."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(96, 96)
        self._buffer: np.ndarray | None = None
        self._pixel: tuple[int, int] | None = None
        self._grid_size = 9

    def set_data(self, buffer: np.ndarray | None, pixel: tuple[int, int] | None) -> None:
        """Updates the display buffer and center pixel."""
        self._buffer = buffer
        self._pixel = pixel
        self.update()

    def set_grid_size(self, size: int) -> None:
        """Sets the odd neighborhood width in pixels (5, 9, or 15)."""
        self._grid_size = size
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        """Draws the magnified neighborhood with a crisp grid and center highlight."""
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(18, 20, 26))
        if self._buffer is None or self._pixel is None:
            painter.setPen(QColor(154, 163, 181))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Hover over image")
            return

        h, w = self._buffer.shape[:2]
        cx, cy = self._pixel
        half = self._grid_size // 2
        patch = np.full((self._grid_size, self._grid_size, 3), 18, dtype=np.uint8)
        sx0, sy0 = max(0, cx - half), max(0, cy - half)
        sx1, sy1 = min(w, cx + half + 1), min(h, cy + half + 1)
        dx0, dy0 = sx0 - (cx - half), sy0 - (cy - half)
        patch[dy0 : dy0 + (sy1 - sy0), dx0 : dx0 + (sx1 - sx0)] = self._buffer[sy0:sy1, sx0:sx1]

        side = min(self.width(), self.height()) - 8
        ox = (self.width() - side) / 2
        oy = (self.height() - side) / 2
        target = QRectF(ox, oy, side, side)
        qimg = QImage(patch.data, self._grid_size, self._grid_size, patch.strides[0], QImage.Format.Format_BGR888)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawImage(target, qimg)

        cell = side / self._grid_size
        painter.setPen(QPen(QColor(60, 66, 82), 1))
        for i in range(self._grid_size + 1):
            painter.drawLine(QPointF(ox + i * cell, oy), QPointF(ox + i * cell, oy + side))
            painter.drawLine(QPointF(ox, oy + i * cell), QPointF(ox + side, oy + i * cell))

        painter.setPen(QPen(QColor(230, 179, 37), 2))
        painter.drawRect(QRectF(ox + half * cell, oy + half * cell, cell, cell))


class HistogramWidget(QWidget):
    """Compact 256-bin histogram for the active image or ROI."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(78)
        self._channels: tuple[ChannelStats, ...] = ()

    def set_channels(self, channels: tuple[ChannelStats, ...]) -> None:
        """Updates the histogram channels and repaints."""
        self._channels = channels
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        """Paints normalized per-channel histogram bars."""
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(18, 20, 26))
        painter.setPen(QPen(QColor(42, 49, 66), 1))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        if not self._channels:
            return

        peak = max((int(ch.histogram.max()) for ch in self._channels if ch.histogram.size), default=0)
        if peak <= 0:
            return
        w = max(1, self.width() - 4)
        h = max(1, self.height() - 6)
        step = w / HISTOGRAM_BINS
        for ch in self._channels:
            if ch.name == "A":
                continue
            color = HIST_COLORS.get(ch.name, QColor(230, 179, 37, 180))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            for i, count in enumerate(ch.histogram):
                if count <= 0:
                    continue
                bar_h = max(1.0, (int(count) / peak) * h)
                painter.drawRect(QRectF(2 + i * step, self.height() - 2 - bar_h, max(1.0, step), bar_h))


# ============================== Inspector Panel ============================== #
class InspectorPanel(QWidget):
    """Collapsible right-hand panel for pixel inspection, ROI stats, and display controls.

    Signals:
        display_changed: Emits a dict of kwargs for ``PixelCanvas.set_display_options``.
        jump_requested: Emits ``(x, y)`` when the user clicks Go to jump to a pixel.
    """

    display_changed = Signal(dict)
    jump_requested = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("inspector_panel")
        self.setFixedWidth(PANEL_WIDTH)

        self._image: LoadedImage | None = None
        self._display_buffer: np.ndarray | None = None
        self._current_sample: PixelSample | None = None
        self._current_stats: RegionStats | None = None
        self._pinned: list[PixelSample] = []
        self._syncing = False

        fixed_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        fixed_font.setPointSize(11)

        container = QWidget()
        body = QVBoxLayout(container)
        body.setContentsMargins(10, 8, 10, 8)
        body.setSpacing(6)

        # ------------------------------ Display ------------------------------ #
        body.addWidget(_section_heading("DISPLAY"))
        display_form = QFormLayout()
        display_form.setSpacing(4)
        display_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.channel_combo = QComboBox()
        for label, key in CHANNEL_OPTIONS:
            self.channel_combo.addItem(label, key)

        self.mask_combo = QComboBox()
        for label, key in MASK_OPTIONS:
            self.mask_combo.addItem(label, key)

        self.range_combo = QComboBox()
        for label, key in RANGE_OPTIONS:
            self.range_combo.addItem(label, key)

        self.vmin_spin = QDoubleSpinBox()
        self.vmax_spin = QDoubleSpinBox()
        for spin in (self.vmin_spin, self.vmax_spin):
            spin.setRange(-65536.0, 65536.0)
            spin.setDecimals(1)
            spin.setMinimumWidth(64)
            spin.setEnabled(False)
        self.vmax_spin.setValue(255.0)
        range_row = QHBoxLayout()
        range_row.setSpacing(4)
        range_row.addWidget(self.vmin_spin, 1)
        range_row.addWidget(self.vmax_spin, 1)

        self.gamma_spin = QDoubleSpinBox()
        self.gamma_spin.setRange(0.1, 5.0)
        self.gamma_spin.setSingleStep(0.1)
        self.gamma_spin.setValue(1.0)

        self.channel_combo.currentIndexChanged.connect(self._emit_display)
        self.mask_combo.currentIndexChanged.connect(self._emit_display)
        self.range_combo.currentIndexChanged.connect(self._on_range_mode_changed)
        self.vmin_spin.valueChanged.connect(self._emit_display)
        self.vmax_spin.valueChanged.connect(self._emit_display)
        self.gamma_spin.valueChanged.connect(self._emit_display)

        display_form.addRow("Channel", self.channel_combo)
        display_form.addRow("Mask", self.mask_combo)
        display_form.addRow("Range", self.range_combo)
        display_form.addRow("Min / Max", range_row)
        display_form.addRow("Gamma", self.gamma_spin)
        body.addLayout(display_form)

        # ------------------------------- Pixel ------------------------------- #
        body.addWidget(_divider())
        pixel_header = QHBoxLayout()
        pixel_header.addWidget(_section_heading("PIXEL"))
        pixel_header.addStretch(1)
        self.loupe_combo = QComboBox()
        for size in LOUPE_SIZES:
            self.loupe_combo.addItem(f"{size}×{size}", size)
        self.loupe_combo.setCurrentIndex(1)
        self.loupe_combo.currentIndexChanged.connect(
            lambda: self.loupe.set_grid_size(int(self.loupe_combo.currentData()))
        )
        pixel_header.addWidget(self.loupe_combo)
        body.addLayout(pixel_header)

        self.loupe = LoupeWidget()
        self._pixel_label = QLabel("Move pointer over image")
        self._pixel_label.setFont(fixed_font)
        self._pixel_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._pixel_label.setWordWrap(True)

        pixel_top = QHBoxLayout()
        pixel_top.setSpacing(8)
        pixel_top.addWidget(self.loupe, 0, Qt.AlignmentFlag.AlignTop)
        pixel_top.addWidget(self._pixel_label, 1)
        body.addLayout(pixel_top)

        pixel_buttons = QHBoxLayout()
        pixel_buttons.setSpacing(4)
        self.pin_button = QPushButton("Pin (P)")
        self.pin_button.clicked.connect(self.pin_current_pixel)
        self.copy_py_button = QPushButton("Copy Py")
        self.copy_py_button.clicked.connect(self._copy_pixel_python)
        self.copy_json_button = QPushButton("JSON")
        self.copy_json_button.clicked.connect(self._copy_pixel_json)
        for btn in (self.pin_button, self.copy_py_button, self.copy_json_button):
            btn.setMinimumWidth(0)
            pixel_buttons.addWidget(btn, 1)
        body.addLayout(pixel_buttons)

        jump_row = QHBoxLayout()
        jump_row.setSpacing(4)
        self.jump_x = QSpinBox()
        self.jump_x.setPrefix("x ")
        self.jump_x.setRange(0, 0)
        self.jump_x.setMinimumWidth(64)
        self.jump_y = QSpinBox()
        self.jump_y.setPrefix("y ")
        self.jump_y.setRange(0, 0)
        self.jump_y.setMinimumWidth(64)
        self.jump_button = QPushButton("Go")
        self.jump_button.setMinimumWidth(44)
        self.jump_button.clicked.connect(lambda: self.jump_requested.emit(self.jump_x.value(), self.jump_y.value()))
        jump_row.addWidget(self.jump_x, 1)
        jump_row.addWidget(self.jump_y, 1)
        jump_row.addWidget(self.jump_button)
        body.addLayout(jump_row)

        # ------------------------------ Pinned ------------------------------- #
        pin_header = QHBoxLayout()
        pin_header.addWidget(_section_heading("PINNED"))
        pin_header.addStretch(1)
        self.clear_pins_button = QPushButton("Clear")
        self.clear_pins_button.clicked.connect(self.clear_pins)
        pin_header.addWidget(self.clear_pins_button)
        body.addLayout(pin_header)

        self._pinned_label = QLabel("None")
        self._pinned_label.setFont(fixed_font)
        self._pinned_label.setWordWrap(True)
        body.addWidget(self._pinned_label)

        # ----------------------------- ROI Stats ----------------------------- #
        body.addWidget(_divider())
        roi_header = QHBoxLayout()
        self._roi_heading = _section_heading("REGION (FULL IMAGE)")
        roi_header.addWidget(self._roi_heading)
        roi_header.addStretch(1)
        self.copy_slice_button = QPushButton("Copy Slice")
        self.copy_slice_button.clicked.connect(self._copy_numpy_slice)
        roi_header.addWidget(self.copy_slice_button)
        body.addLayout(roi_header)

        self.histogram = HistogramWidget()
        body.addWidget(self.histogram)

        self._roi_label = QLabel("No image open")
        self._roi_label.setFont(fixed_font)
        self._roi_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._roi_label.setWordWrap(True)
        body.addWidget(self._roi_label)
        body.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(container)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    # ------------------------------- Public API ------------------------------ #
    @property
    def pinned_count(self) -> int:
        """Number of pinned pixels currently stored."""
        return len(self._pinned)

    def pixel_summary_text(self) -> str:
        """Current pixel readout text."""
        return self._pixel_label.text()

    def roi_summary_text(self) -> str:
        """Current ROI summary text."""
        return self._roi_label.text()

    def sync_display(self, *, channel: str, mask_mode: str, range_mode: str, gamma: float) -> None:
        """Synchronizes combo boxes with canvas state without emitting signals."""
        self._syncing = True
        try:
            for combo, value in (
                (self.channel_combo, channel),
                (self.mask_combo, mask_mode),
                (self.range_combo, range_mode),
            ):
                index = combo.findData(value)
                if index >= 0:
                    combo.setCurrentIndex(index)
            self.gamma_spin.setValue(gamma)
            manual = range_mode == "manual"
            self.vmin_spin.setEnabled(manual)
            self.vmax_spin.setEnabled(manual)
        finally:
            self._syncing = False

    def set_image(
        self,
        image: LoadedImage | None,
        *,
        display_buffer: np.ndarray | None = None,
        box: tuple[int, int, int, int] | None = None,
    ) -> None:
        """Updates image metadata, jump limits, and ROI statistics."""
        image_changed = self._image is None or image is None or self._image.path != image.path
        self._image = image
        self._display_buffer = (
            display_buffer
            if display_buffer is not None
            else (
                None
                if image is None
                else (image.color_display if image.color_display is not None else image.gray_display)
            )
        )
        if image is None:
            self._current_sample = None
            self._current_stats = None
            self.loupe.set_data(None, None)
            self.histogram.set_channels(())
            self._pixel_label.setText("No image open")
            self._roi_label.setText("No image open")
            return

        if image_changed:
            width, height = image.size
            self.jump_x.setRange(0, max(0, width - 1))
            self.jump_y.setRange(0, max(0, height - 1))
            lo, hi = dtype_range(image.values.dtype)
            self._syncing = True
            self.vmin_spin.setValue(lo)
            self.vmax_spin.setValue(hi)
            self._syncing = False
            self.clear_pins()

        self.set_region(box)

    def set_region(self, box: tuple[int, int, int, int] | None) -> None:
        """Recomputes ROI statistics and histogram for ``box`` or the full image."""
        if self._image is None:
            return
        stats = compute_region_stats(self._image, box)
        self._current_stats = stats
        self._roi_heading.setText("REGION (SELECTED BOX)" if box is not None else "REGION (FULL IMAGE)")
        self.histogram.set_channels(stats.channels)

        lines = [f"{stats.width} × {stats.height} px  ·  {stats.area:,} px  ·  {stats.aspect_ratio:.2f}:1"]
        for ch in stats.channels:
            lines.append(
                f"{ch.name:<4} min {_fmt(ch.minimum)}  med {_fmt(ch.median)}  max {_fmt(ch.maximum)}\n"
                f"     mean {_fmt(ch.mean)}  std {_fmt(ch.std)}"
            )
        extras = [f"zero {stats.zero_count:,}", f"sat {stats.saturated_count:,}"]
        if stats.nan_count:
            extras.append(f"NaN {stats.nan_count:,}")
        if stats.inf_count:
            extras.append(f"Inf {stats.inf_count:,}")
        if stats.unique_count is not None:
            extras.append(f"uniq {stats.unique_count:,}")
        lines.append(" · ".join(extras))
        if stats.top_values:
            top = ", ".join(f"{val}:{cnt}" for val, cnt in stats.top_values[:4])
            lines.append(f"top  {top}")
        self._roi_label.setText("\n".join(lines))

    def set_cursor(self, pixel: tuple[int, int] | None) -> None:
        """Updates the live pixel readout and loupe for ``pixel``."""
        self.loupe.set_data(self._display_buffer, pixel)
        if self._image is None or pixel is None:
            self._current_sample = None
            self._pixel_label.setText("Move pointer over image")
            return
        sample = sample_pixel(self._image, *pixel)
        self._current_sample = sample
        lines = [f"xy   ({sample.x}, {sample.y})   uv ({sample.u:.3f}, {sample.v:.3f})"]
        if sample.rgb is not None and sample.bgr is not None:
            r, g, b = (_fmt(v) for v in sample.rgb)
            lines.append(f"RGB  ({r}, {g}, {b})   {sample.hex_color}")
            lines.append(f"BGR  ({b}, {g}, {r})")
            lines.append(f"Norm ({', '.join(f'{v:.3f}' for v in sample.normalized)})")
        else:
            kind = "Mask" if sample.is_label_mask else "Gray"
            lines.append(f"{kind:<4} {_fmt(sample.gray)}   Norm {sample.normalized[0]:.3f}   {sample.hex_color}")
        if sample.alpha is not None:
            lines.append(f"A    {_fmt(sample.alpha)}")
        h, s, v = sample.hsv
        l_val, a_val, b_val = sample.lab
        lines.append(f"HSV  ({h:.0f}°, {s:.0f}%, {v:.0f}%)")
        lines.append(f"LAB  ({l_val:.1f}, {a_val:+.1f}, {b_val:+.1f})  [{sample.dtype_name}]")
        self._pixel_label.setText("\n".join(lines))

    def pin_current_pixel(self) -> PixelSample | None:
        """Adds the hovered pixel to the pinned comparison list and returns it."""
        if self._current_sample is None:
            return None
        self._pinned.append(self._current_sample)
        if len(self._pinned) > 8:
            self._pinned = self._pinned[-8:]
        self._refresh_pins()
        return self._current_sample

    def clear_pins(self) -> None:
        """Clears all pinned pixels."""
        self._pinned.clear()
        self._refresh_pins()

    # -------------------------------- Helpers -------------------------------- #
    def _refresh_pins(self) -> None:
        if not self._pinned:
            self._pinned_label.setText("None")
            return
        lines = []
        for idx, sample in enumerate(self._pinned, 1):
            if sample.rgb is not None:
                val = f"RGB({','.join(_fmt(c) for c in sample.rgb)})"
            else:
                val = _fmt(sample.gray)
            lines.append(f"{idx}. ({sample.x},{sample.y}) {val} {sample.hex_color}")
        self._pinned_label.setText("\n".join(lines))

    def _on_range_mode_changed(self) -> None:
        manual = self.range_combo.currentData() == "manual"
        self.vmin_spin.setEnabled(manual)
        self.vmax_spin.setEnabled(manual)
        self._emit_display()

    def _emit_display(self) -> None:
        if self._syncing:
            return
        self.display_changed.emit(
            {
                "channel": str(self.channel_combo.currentData()),
                "mask_mode": str(self.mask_combo.currentData()),
                "range_mode": str(self.range_combo.currentData()),
                "vmin": float(self.vmin_spin.value()),
                "vmax": float(self.vmax_spin.value()),
                "gamma": float(self.gamma_spin.value()),
            }
        )

    def _copy_pixel_python(self) -> None:
        if self._current_sample is not None:
            QApplication.clipboard().setText(self._current_sample.python_snippet())

    def _copy_pixel_json(self) -> None:
        if self._current_sample is not None:
            QApplication.clipboard().setText(self._current_sample.json_snippet())

    def _copy_numpy_slice(self) -> None:
        if self._current_stats is not None:
            QApplication.clipboard().setText(self._current_stats.numpy_slice())


def _section_heading(title: str) -> QLabel:
    """Compact muted section label matching the viewer's dark chrome."""
    label = QLabel(title)
    label.setStyleSheet("color: #9aa3b5; font-size: 11px; font-weight: 600; letter-spacing: 0.6px;")
    return label


def _divider() -> QFrame:
    """Thin horizontal separator inside the inspector panel."""
    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    line.setStyleSheet("color: #2a3142;")
    return line
