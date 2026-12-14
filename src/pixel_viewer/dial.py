"""A precision scroll wheel on the side of the window for moving through a folder."""

# ================================== Imports ================================== #
# Standard Library
import math

# Third-party
from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRect, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (
    QColor,
    QEnterEvent,
    QFont,
    QFontDatabase,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

# ================================== Constants ================================ #
DIAL_WIDTH = 56
WHEEL_WIDTH = 22.0
TRACK_TOP = 48.0
TRACK_BOTTOM = 20.0
VISIBLE_NOTCHES_HALF = 13
WHEEL_UNITS_PER_IMAGE = 120
FINE_DRAG_PIXELS = 6
DRAG_START_PIXELS = 3
ROLL_MS = 130

PANEL_COLOR = QColor(20, 23, 31)
EDGE_COLOR = QColor(42, 49, 66)
WELL_COLOR = QColor(12, 14, 20)
ACCENT_COLOR = QColor(230, 179, 37)
INDEX_COLOR = QColor(242, 244, 248)
MUTED_COLOR = QColor(138, 148, 168)
RAIL_BG_COLOR = QColor(34, 40, 54)


# =================================== Dial ==================================== #
class FrameDial(QWidget):
    """Precision rotary scroll wheel. Rolling or dragging it moves through the open folder.

    Stills, GIFs and videos are one list. A short folder moves one file every few pixels of drag. A long folder
    maps the height of the wheel onto the whole folder, so one drag can reach any file. One wheel notch is one file.

    Signals:
        index_selected: The file index the user rolled to.
    """

    index_selected = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Creates an empty wheel.

        Args:
            parent: Owning widget.
        """
        super().__init__(parent)
        self.setObjectName("frame_dial")
        self.setFixedWidth(DIAL_WIDTH)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAccessibleName("Folder scroll wheel")
        self.setToolTip("Scroll or drag to move through images, GIFs and videos")

        self._index = 0
        self._count = 0
        self._label = ""
        self._offset = 0.0
        self._hovered = False
        self._wheel_accumulator = 0.0
        self._drag_origin_y: float | None = None
        self._drag_origin_index = 0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(ROLL_MS)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._on_roll)

    # -------------------------------- State ---------------------------------- #
    @property
    def index(self) -> int:
        """Selected file index, or 0 when the folder is empty."""
        return self._index

    @property
    def count(self) -> int:
        """Number of files the wheel can reach."""
        return self._count

    @property
    def label(self) -> str:
        """Name of the file currently on the wheel."""
        return self._label

    def set_position(self, index: int, count: int, label: str = "") -> None:
        """Shows ``index`` within a folder of ``count`` files without emitting ``index_selected``.

        A one-file step rolls the wheel into the next detent. A jump, or a new folder, lands immediately.
        A drag in progress keeps the wheel under the pointer.

        Args:
            index: Selected position, clamped to the folder.
            count: Number of files. Zero draws an idle wheel.
            label: File name shown in the wheel tooltip.
        """
        count_changed = count != self._count
        self._count = max(count, 0)
        self._label = label
        last = max(self._count - 1, 0)
        index = min(max(index, 0), last)
        self._index = index
        if label:
            self.setToolTip(f"{label} ({index + 1} / {self._count}) — scroll or drag to scrub")
        else:
            self.setToolTip("Scroll or drag to move through images, GIFs and videos")
        if self._drag_origin_y is not None:
            self.update()
            return
        distance = abs(self._offset - index)
        if count_changed or distance > 1.01:
            self._animation.stop()
            self._offset = float(index)
        elif distance > 0.01:
            self._animate_to(float(index))
        self.update()

    def _select(self, index: int) -> None:
        """Clamps ``index`` and tells the window when the selection changed."""
        if self._count < 2:
            return
        clamped = min(max(index, 0), self._count - 1)
        if clamped == self._index:
            return
        self._index = clamped
        self.update()
        self.index_selected.emit(clamped)

    def _track(self) -> QRectF:
        """The sleek recessed capsule the cylindrical ticks roll inside."""
        height = max(self.height() - TRACK_TOP - TRACK_BOTTOM, 48.0)
        return QRectF(14.0, TRACK_TOP, WHEEL_WIDTH, height)

    def _pixels_per_image(self) -> float:
        """Drag distance that advances one file. Long folders use the whole wheel as the range."""
        span = max(self._count - 1, 1)
        travel = max(self._track().height(), 1.0)
        if span * FINE_DRAG_PIXELS <= travel:
            return float(FINE_DRAG_PIXELS)
        return travel / span

    def _animate_to(self, target: float) -> None:
        """Rolls the wheel from where it is to ``target``."""
        self._animation.stop()
        self._animation.setStartValue(self._offset)
        self._animation.setEndValue(target)
        self._animation.start()

    def _on_roll(self, value: object) -> None:
        """Applies one frame of a detent animation."""
        if self._drag_origin_y is not None or not isinstance(value, (int, float)):
            return
        self._offset = float(value)
        self.update()

    # -------------------------------- Paint ---------------------------------- #
    def paintEvent(self, event: QPaintEvent) -> None:
        """Draws the slim housing, precision rotary wheel, center reticle, and progress rail."""
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), PANEL_COLOR)
        painter.fillRect(0, 0, 1, self.height(), EDGE_COLOR)
        self._draw_heading(painter)
        track = self._track()
        self._draw_wheel(painter, track)
        self._draw_reticle(painter, track)
        self._draw_progress_rail(painter, track)

    def _draw_heading(self, painter: QPainter) -> None:
        """Draws the compact 1-based index and total above the wheel."""
        fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        index_font = QFont(fixed)
        index_font.setPixelSize(14)
        index_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(index_font)
        painter.setPen(INDEX_COLOR if self._count else MUTED_COLOR)
        number = "–" if self._count == 0 else str(self._index + 1)
        painter.drawText(QRect(2, 8, self.width() - 4, 18), Qt.AlignmentFlag.AlignCenter, number)

        total_font = QFont(fixed)
        total_font.setPixelSize(10)
        painter.setFont(total_font)
        painter.setPen(MUTED_COLOR)
        total = "" if self._count == 0 else f"/ {self._count}"
        painter.drawText(QRect(2, 26, self.width() - 4, 14), Qt.AlignmentFlag.AlignCenter, total)

    def _draw_wheel(self, painter: QPainter, track: QRectF) -> None:
        """Draws a recessed anodized rotary drum with cylindrical perspective tick marks."""
        radius = track.width() / 2.0
        well = track.adjusted(-1.5, -1.5, 1.5, 1.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(WELL_COLOR)
        painter.drawRoundedRect(well, radius + 1.5, radius + 1.5)

        clip = QPainterPath()
        clip.addRoundedRect(track, radius, radius)
        painter.save()
        painter.setClipPath(clip)

        # Brushed dark-anodized horizontal curvature shading
        body = QLinearGradient(track.topLeft(), track.topRight())
        body.setColorAt(0.0, QColor(14, 17, 24))
        body.setColorAt(0.24, QColor(28, 33, 45))
        body.setColorAt(0.50, QColor(44, 51, 68))
        body.setColorAt(0.76, QColor(26, 31, 42))
        body.setColorAt(1.0, QColor(12, 15, 22))
        painter.fillRect(track, body)

        self._draw_cylindrical_ticks(painter, track)

        # Soft specular vertical highlight down the crown of the wheel
        sheen = QLinearGradient(track.topLeft(), track.topRight())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
        sheen.setColorAt(0.45, QColor(255, 255, 255, 14 if self._hovered else 8))
        sheen.setColorAt(0.55, QColor(255, 255, 255, 20 if self._hovered else 12))
        sheen.setColorAt(0.75, QColor(255, 255, 255, 0))
        painter.fillRect(track, sheen)

        # Top and bottom depth vignette so ticks disappear smoothly into the housing
        vignette = QLinearGradient(track.topLeft(), track.bottomLeft())
        vignette.setColorAt(0.0, QColor(10, 12, 18, 235))
        vignette.setColorAt(0.18, QColor(10, 12, 18, 0))
        vignette.setColorAt(0.82, QColor(10, 12, 18, 0))
        vignette.setColorAt(1.0, QColor(10, 12, 18, 235))
        painter.fillRect(track, vignette)
        painter.restore()

        active = self._drag_origin_y is not None
        bezel = QColor(230, 179, 37, 150) if active else (QColor(92, 104, 130) if self._hovered else QColor(52, 60, 78))
        painter.setPen(QPen(bezel, 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(track, radius, radius)

    def _draw_cylindrical_ticks(self, painter: QPainter, track: QRectF) -> None:
        """Projects notch ticks onto a cylinder so spacing compresses naturally toward the poles."""
        center_y = track.center().y()
        half_h = track.height() / 2.0
        base = round(self._offset)
        step_angle = (math.pi / 2.0) / VISIBLE_NOTCHES_HALF

        for notch in range(base - VISIBLE_NOTCHES_HALF, base + VISIBLE_NOTCHES_HALF + 1):
            delta = notch - self._offset
            theta = delta * step_angle
            if abs(theta) >= math.pi / 2.0 - 0.04:
                continue
            y = center_y + half_h * math.sin(theta)
            facing = math.cos(theta)
            is_major = notch % 5 == 0
            is_center = abs(delta) < 0.45 and self._count > 1

            inset = 3.0 if (is_major or is_center) else 5.5
            x0 = track.left() + inset
            x1 = track.right() - inset

            if is_center:
                color = QColor(ACCENT_COLOR)
                color.setAlpha(int(235 * facing))
                painter.setPen(QPen(color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(x0, y), QPointF(x1, y))
            else:
                # Subtle dark engraved groove + crisp light edge
                groove = QColor(8, 10, 14, int(170 * facing))
                painter.setPen(QPen(groove, 1.2 if is_major else 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(x0, y), QPointF(x1, y))
                edge_alpha = int((115 if is_major else 65) * facing)
                edge = QColor(185, 198, 222, edge_alpha)
                painter.setPen(QPen(edge, 0.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(x0, y + 1.1), QPointF(x1, y + 1.1))

    def _draw_reticle(self, painter: QPainter, track: QRectF) -> None:
        """Draws crisp precision index marks flanking the center detent."""
        center_y = track.center().y()
        color = ACCENT_COLOR if self._count > 1 else MUTED_COLOR
        painter.setPen(QPen(color, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(track.left() - 5.5, center_y), QPointF(track.left() - 2.0, center_y))
        painter.drawLine(QPointF(track.right() + 2.0, center_y), QPointF(track.right() + 5.5, center_y))

    def _draw_progress_rail(self, painter: QPainter, track: QRectF) -> None:
        """Draws a minimalist vertical position rail showing where the current frame sits in the folder."""
        rail_x = track.right() + 9.0
        rail_w = 3.0
        rail = QRectF(rail_x, track.top() + 8.0, rail_w, max(track.height() - 16.0, 12.0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(RAIL_BG_COLOR)
        painter.drawRoundedRect(rail, 1.5, 1.5)

        if self._count < 2:
            return
        ratio = self._index / (self._count - 1)
        thumb_h = max(min(rail.height() / self._count, 28.0), 10.0)
        thumb_y = rail.top() + ratio * (rail.height() - thumb_h)
        thumb = QRectF(rail_x, thumb_y, rail_w, thumb_h)
        painter.setBrush(ACCENT_COLOR)
        painter.drawRoundedRect(thumb, 1.5, 1.5)

    # -------------------------------- Input ---------------------------------- #
    def enterEvent(self, event: QEnterEvent) -> None:
        """Highlights the dial bezel on hover."""
        self._hovered = True
        if self._count >= 2 and self._drag_origin_y is None:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        """Restores the idle bezel when the pointer leaves."""
        self._hovered = False
        if self._drag_origin_y is None:
            self.unsetCursor()
        self.update()
        super().leaveEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Steps one file per wheel notch. Scroll down moves to a later file."""
        event.accept()
        if self._count < 2 or event.phase() == Qt.ScrollPhase.ScrollMomentum:
            return
        delta = event.angleDelta().y() or event.angleDelta().x()
        # * Keep the wheel matched to the platform: a downward scroll always moves to a later file.
        if event.inverted():
            delta = -delta
        self._wheel_accumulator += delta
        if abs(self._wheel_accumulator) < WHEEL_UNITS_PER_IMAGE:
            return
        steps = int(self._wheel_accumulator / WHEEL_UNITS_PER_IMAGE)
        self._wheel_accumulator -= steps * WHEEL_UNITS_PER_IMAGE
        self._select(self._index - steps)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Starts a drag that rolls the wheel with the pointer."""
        if event.button() == Qt.MouseButton.LeftButton and self._count >= 2:
            self._animation.stop()
            self._offset = float(self._index)
            self._drag_origin_y = event.position().y()
            self._drag_origin_index = self._index
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Rolls by the drag distance. A small movement is ignored so a click does not change files."""
        if self._drag_origin_y is None:
            return
        delta = event.position().y() - self._drag_origin_y
        if abs(delta) < DRAG_START_PIXELS:
            return
        raw = self._drag_origin_index + delta / self._pixels_per_image()
        limit = float(max(self._count - 1, 0))
        self._offset = min(max(raw, 0.0), limit)
        steps = math.trunc(delta / self._pixels_per_image())
        self._select(self._drag_origin_index + steps)
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Lets the wheel settle into the detent it landed on."""
        if event.button() == Qt.MouseButton.LeftButton and self._drag_origin_y is not None:
            self._drag_origin_y = None
            self.setCursor(
                Qt.CursorShape.OpenHandCursor if self._hovered and self._count >= 2 else Qt.CursorShape.ArrowCursor
            )
            self._animate_to(float(self._index))
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)
