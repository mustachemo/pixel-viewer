"""Image decoding and folder browsing with background prefetch."""

# ================================== Imports ================================== #
# Standard Library
import re
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

# Third-party
import cv2
import numpy as np

# ================================== Constants ================================ #
IMAGE_SUFFIXES = frozenset({".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff"})
MOTION_SUFFIXES = frozenset({".avi", ".gif", ".m4v", ".mkv", ".mov", ".mp4", ".webm"})
VIEWABLE_SUFFIXES = IMAGE_SUFFIXES | MOTION_SUFFIXES
MAX_LABEL_COUNT = 64
# * Coprime with 256 so (id * LABEL_COLOR_STEP) % 256 visits all 256 palette slots without colliding.
LABEL_COLOR_STEP = 47
PREFETCH_RADIUS = 2
CACHE_SIZE = 2 * PREFETCH_RADIUS + 3
PREFETCH_WORKERS = 2

# * A fixed ID → color lookup (instead of normalizing each mask) keeps a part the same color on every frame.
_LABEL_PALETTE = cv2.applyColorMap(np.arange(256, dtype=np.uint8).reshape(256, 1), cv2.COLORMAP_TURBO).reshape(256, 3)


# ================================= Dataclasses =============================== #
type SourceVersion = tuple[int, int, int, int]


def source_version(path: Path) -> SourceVersion:
    """Identifies both in-place edits and replacements without retaining a second copy of the pixels."""
    info = path.stat()
    return info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@dataclass(frozen=True)
class LoadedImage:
    """A decoded image plus the buffers the viewer paints and labels.

    Attributes:
        path: Source file.
        values: Pixel values printed in each cell: H×W for single-channel images, H×W×3 (BGR) otherwise.
        gray_values: H×W luminance; the same array as ``values`` for single-channel images.
        color_display: Contiguous uint8 BGR buffer for the original view, or None for single-channel images.
        gray_display: Contiguous uint8 BGR buffer for the grayscale view; label masks use a fixed color palette.
        is_label_mask: True for single-channel images holding a handful of integer part IDs.
        version: File identity at decode time, or None for frames supplied from memory.
        alpha: Contiguous H×W alpha channel when the source image has one, otherwise None.
    """

    path: Path
    values: np.ndarray
    gray_values: np.ndarray
    color_display: np.ndarray | None
    gray_display: np.ndarray
    is_label_mask: bool
    version: SourceVersion | None = None
    alpha: np.ndarray | None = None

    @property
    def is_single_channel(self) -> bool:
        """True when each pixel has one value (grayscale images and label masks)."""
        return self.values.ndim == 2

    @property
    def size(self) -> tuple[int, int]:
        """Image (width, height) in pixels."""
        return self.values.shape[1], self.values.shape[0]


# ================================== Loading ================================== #
def dtype_range(dtype: np.dtype) -> tuple[float, float]:
    """Returns the canonical display range ``(min, max)`` for ``dtype``."""
    if dtype.kind in ("u", "i"):
        info = np.iinfo(dtype)
        return float(info.min), float(info.max)
    return 0.0, 1.0


def colorize_labels(values: np.ndarray) -> np.ndarray:
    """Maps integer label IDs to a deterministic, collision-free 256-color BGR palette."""
    indices = (values.astype(np.uint64) * LABEL_COLOR_STEP) % 256
    return np.ascontiguousarray(_LABEL_PALETTE[indices])


def scale_to_uint8(
    array: np.ndarray,
    *,
    vmin: float | None = None,
    vmax: float | None = None,
    gamma: float = 1.0,
) -> np.ndarray:
    """Maps ``array`` to uint8 using a consistent dtype range or explicit ``(vmin, vmax)`` and ``gamma``."""
    if array.dtype == np.uint8 and vmin is None and vmax is None and gamma == 1.0:
        return np.ascontiguousarray(array)

    default_min, default_max = dtype_range(array.dtype)
    lo = default_min if vmin is None else float(vmin)
    hi = default_max if vmax is None else float(vmax)
    span = hi - lo
    if span <= 0.0:
        return np.zeros(array.shape, dtype=np.uint8)

    scaled = (array.astype(np.float32) - lo) / span
    np.nan_to_num(scaled, copy=False, nan=0.0, posinf=1.0, neginf=0.0)
    np.clip(scaled, 0.0, 1.0, out=scaled)
    if gamma != 1.0 and gamma > 0.0:
        np.power(scaled, 1.0 / gamma, out=scaled)
    return np.ascontiguousarray((scaled * 255.0 + 0.5).astype(np.uint8))


def _to_uint8(array: np.ndarray) -> np.ndarray:
    """Returns uint8 arrays unchanged and scales higher bit-depths consistently by their dtype range."""
    return scale_to_uint8(array)


def render_display(
    image: LoadedImage,
    *,
    channel: str = "rgb",
    mask_mode: str = "auto",
    range_mode: str = "full",
    vmin: float | None = None,
    vmax: float | None = None,
    gamma: float = 1.0,
) -> np.ndarray:
    """Builds a contiguous H×W×3 uint8 BGR display buffer without mutating ``image``.

    Args:
        image: Source ``LoadedImage``.
        channel: One of ``"rgb"``, ``"gray"``, ``"r"``, ``"g"``, ``"b"``, or ``"a"``.
        mask_mode: ``"auto"`` (use detected flag), ``"mask"`` (force palette), or ``"gray"`` (disable palette).
        range_mode: ``"full"`` (canonical dtype range), ``"auto"`` (per-image min/max), or ``"manual"``.
        vmin: Lower display bound when ``range_mode == "manual"``.
        vmax: Upper display bound when ``range_mode == "manual"``.
        gamma: Display gamma (1.0 is linear).

    Returns:
        Contiguous H×W×3 uint8 BGR buffer ready for ``QImage``.
    """
    is_default_tone = range_mode == "full" and gamma == 1.0
    if is_default_tone and mask_mode == "auto":
        if channel == "rgb" and image.color_display is not None:
            return image.color_display
        if channel in ("rgb", "gray"):
            return image.gray_display

    show_mask = (
        mask_mode == "mask" or (mask_mode == "auto" and image.is_label_mask)
    ) and image.gray_values.dtype.kind == "u"

    if channel in ("rgb", "gray") and (channel == "gray" or image.is_single_channel):
        if show_mask and is_default_tone:
            return colorize_labels(image.gray_values)
        source = image.gray_values
    elif channel == "a" and image.alpha is not None:
        source = image.alpha
    elif channel in ("r", "g", "b") and not image.is_single_channel:
        index = {"b": 0, "g": 1, "r": 2}[channel]
        source = image.values[:, :, index]
    elif channel == "rgb" and not image.is_single_channel:
        source = image.values
    else:
        source = image.gray_values

    lo: float | None = None
    hi: float | None = None
    if range_mode == "auto":
        finite = source[np.isfinite(source)] if source.dtype.kind == "f" else source
        if finite.size:
            lo, hi = float(finite.min()), float(finite.max())
    elif range_mode == "manual":
        lo, hi = vmin, vmax

    u8 = scale_to_uint8(source, vmin=lo, vmax=hi, gamma=gamma)
    if u8.ndim == 2:
        return np.ascontiguousarray(cv2.cvtColor(u8, cv2.COLOR_GRAY2BGR))
    return u8


def is_motion(path: Path) -> bool:
    """True for a GIF or video, which the viewer plays instead of decoding as one still image."""
    return path.suffix.lower() in MOTION_SUFFIXES


def loaded_from_array(
    path: Path, raw: np.ndarray, *, detect_mask: bool = True, version: SourceVersion | None = None
) -> LoadedImage:
    """Builds the viewer buffers for an array already in OpenCV's layout.

    Args:
        path: File the pixels came from. Stored on the result; not read again.
        raw: H×W or H×W×C array. Color is BGR. Alpha is stored separately; replicated channels are collapsed.
        detect_mask: Look for a label mask. Video playback turns this off so each frame is not scanned twice.
        version: Source file identity captured before decoding a still.

    Returns:
        The buffers the canvas paints and labels.
    """
    alpha: np.ndarray | None = None
    if raw.ndim == 3:
        if raw.shape[2] >= 4:
            alpha = np.ascontiguousarray(raw[:, :, 3])
        bgr = raw[:, :, :3]
        if detect_mask:
            is_replicated = (bgr[:, :, 0] == bgr[:, :, 1]).all() and (bgr[:, :, 1] == bgr[:, :, 2]).all()
            raw = np.ascontiguousarray(bgr[:, :, 0] if is_replicated else bgr)
        else:
            raw = np.ascontiguousarray(bgr)

    is_single_channel = raw.ndim == 2
    # * np.bincount is much faster than np.unique on multi-megapixel masks, which matters when browsing quickly.
    is_label_mask = bool(
        detect_mask
        and is_single_channel
        and raw.dtype.kind == "u"
        and np.count_nonzero(np.bincount(raw.ravel())) <= MAX_LABEL_COUNT
    )
    gray_values = raw if is_single_channel else cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY)
    if is_label_mask:
        gray_display = colorize_labels(raw)
    else:
        gray_display = cv2.cvtColor(_to_uint8(gray_values), cv2.COLOR_GRAY2BGR)

    return LoadedImage(
        path=path,
        values=raw,
        gray_values=gray_values,
        color_display=None if is_single_channel else _to_uint8(raw),
        gray_display=gray_display,
        is_label_mask=is_label_mask,
        version=version,
        alpha=alpha,
    )


def load_image(path: Path) -> LoadedImage:
    """Decodes an image file into the buffers the viewer needs.

    Alpha is dropped, and images whose B, G and R channels are identical (such as the dataset's part masks) are
    collapsed to one channel so each cell shows a single value.

    Args:
        path: Image file to decode.

    Returns:
        The decoded image and its display buffers.

    Raises:
        ValueError: If OpenCV cannot decode the file.
    """
    try:
        version = source_version(path)
    except OSError as error:
        raise ValueError(f"Could not decode image: {path}") from error
    raw = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if raw is None:
        raise ValueError(f"Could not decode image: {path}")
    return loaded_from_array(path, raw, version=version)


def natural_sort_key(path: Path) -> list[int | str]:
    """Sort key that orders numbered files as people expect: ``img_2`` before ``img_10``."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path.name)]


# ================================ Folder Browsing ============================ #
class ImageFolder:
    """The images in one folder in natural order, with the current image's neighbours decoded in the background."""

    def __init__(self, start: Path, loader: Callable[[Path], LoadedImage] = load_image) -> None:
        """Lists the folder containing ``start``, or ``start`` itself when it is a folder.

        Args:
            start: An image file to open, or a folder to open at its first image.
            loader: Decodes one file; injectable for tests.

        Raises:
            FileNotFoundError: If ``start`` does not exist or its folder has no supported images or videos.
            ValueError: If ``start`` is a file with an unsupported extension.
        """
        start = start.expanduser().resolve()
        if not start.exists():
            raise FileNotFoundError(f"No such file or folder: {start}")
        if start.is_file() and start.suffix.lower() not in VIEWABLE_SUFFIXES:
            supported = ", ".join(sorted(VIEWABLE_SUFFIXES))
            raise ValueError(f"Unsupported file type '{start.suffix}'. Supported: {supported}")

        self.folder = start if start.is_dir() else start.parent
        self.paths = sorted(
            (
                path
                for path in self.folder.iterdir()
                if path.is_file() and not path.name.startswith(".") and path.suffix.lower() in VIEWABLE_SUFFIXES
            ),
            key=natural_sort_key,
        )
        if not self.paths:
            raise FileNotFoundError(f"No supported images or videos in {self.folder}")
        self.index = self.paths.index(start) if start.is_file() else 0

        self._loader = loader
        self._executor = ThreadPoolExecutor(max_workers=PREFETCH_WORKERS, thread_name_prefix="pixel-viewer-prefetch")
        self._cache: OrderedDict[Path, Future[LoadedImage]] = OrderedDict()

    @property
    def current_path(self) -> Path:
        """Path of the selected image."""
        return self.paths[self.index]

    def still_paths(self) -> tuple[Path, ...]:
        """Still images in folder order. GIFs and videos are left out of an animation export."""
        return tuple(path for path in self.paths if path.suffix.lower() in IMAGE_SUFFIXES)

    def move_to(self, index: int) -> bool:
        """Selects the image at ``index``, clamped to the folder.

        Args:
            index: Position in ``paths``; values past either end select the first or last image.

        Returns:
            True if the selection changed.
        """
        clamped = min(max(index, 0), len(self.paths) - 1)
        changed = clamped != self.index
        self.index = clamped
        return changed

    def current(self) -> LoadedImage:
        """Returns the selected image, waiting for it to decode if needed, and prefetches its neighbours.

        Returns:
            The decoded image at ``index``.

        Raises:
            ValueError: If the file cannot be decoded.
        """
        path = self.current_path
        try:
            image = self._request(path).result()
        except ValueError:
            self._cache.pop(path, None)
            raise

        for distance in range(1, PREFETCH_RADIUS + 1):
            for neighbour in (self.index + distance, self.index - distance):
                if 0 <= neighbour < len(self.paths) and not is_motion(self.paths[neighbour]):
                    self._request(self.paths[neighbour])
        # * Mark the current image most recently used so eviction never drops what is on screen.
        self._cache.move_to_end(path)
        return image

    def close(self) -> None:
        """Stops background decoding and cancels pending prefetches."""
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _request(self, path: Path) -> Future[LoadedImage]:
        """Returns the decode for ``path``, scheduling it if needed and evicting the least recently used entry."""
        if path in self._cache:
            self._cache.move_to_end(path)
            return self._cache[path]
        future = self._executor.submit(self._loader, path)
        self._cache[path] = future
        while len(self._cache) > CACHE_SIZE:
            _, evicted = self._cache.popitem(last=False)
            evicted.cancel()
        return future
