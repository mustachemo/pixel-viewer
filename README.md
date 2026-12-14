<div align="center">

# Pixel Viewer

**A fast, native image viewer that shows the value of every pixel as you zoom in.**

Built for inspecting renders, datasets and segmentation masks: zoom into any region and read the exact
R, G, B (or grayscale) value of each pixel, then flip through the rest of the folder with the arrow keys
without losing your place.

[![CI](https://github.com/mustachemo/pixel-viewer/actions/workflows/ci.yml/badge.svg)](https://github.com/mustachemo/pixel-viewer/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mustachemo/pixel-viewer)](https://github.com/mustachemo/pixel-viewer/releases/latest)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue)](https://www.python.org/)
[![Platforms](https://img.shields.io/badge/platforms-macOS%20%7C%20Linux-lightgrey)](#installation)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

<br>

<img src="assets/demo.gif" alt="Pixel Viewer on macOS: browsing a folder of images and zooming in until each pixel shows its value" width="800">

</div>

## Features

- **Per-pixel values.** A pixel grid appears at 8×. Values appear at 24× in grayscale, and at 32× as R, G and B
  in red, green and blue.
- **[Precision Inspector & Pixel Ruler](#precision-inspection).** Toggle a collapsible right-hand inspector
  (**I**) with a magnified pixel loupe, RGB/BGR/HEX/HSV/LAB readouts, pinned pixel comparison (**P**),
  jump-to-`(x, y)`, channel isolation (`R`/`G`/`B`/`A`), non-destructive display range & gamma controls,
  live ROI histogram & statistics with NumPy slice copy, and an interactive **Pixel Ruler** (**M**) for
  measuring Euclidean distance, `Δx`, `Δy`, and angle.
- **[Multi-box cropping](#crop-multiple-regions).** Draw several boxes on a still image, adjust them at any
  zoom level, and save each region as a separate, lossless PNG. The original stays untouched.
- **Folder & dataset browsing.** **←** / **→** step through every file in the folder in natural order (`img_2` before
  `img_10`), stills, GIFs and videos together. Opening a dataset with subfolders opens a filterable **Folders**
  tree on the left (**F**) with file-count badges, parent (`↑`) navigation, and instant refresh (`↻`). Zoom and
  position stay put across frames, and nearby stills decode in the background.
- **Made for masks.** Images whose channels are identical collapse to one value per pixel. Label masks get a
  collision-free, fixed color per ID (`0..255`) that stays consistent across frames, with an override in
  **View → Mask Display**.
- **Native and fast.** Qt with native menus, trackpad scrolling, pinch-to-zoom and Retina/HiDPI rendering. Only the
  visible pixels are drawn.
- **Precise navigation.** Zoom always happens around the pointer. Pan by dragging or with W A S D. Press **C** to
  zoom straight to the object, and **R** to fit the whole image.
- **Handles real data.** 8- and 16-bit PNG, TIFF, JPEG and BMP, with or without alpha. 16-bit and float images
  use full-dtype scaling by default so brightness stays comparable across frames, with `Auto min-max`, custom
  `Min`/`Max`, and gamma controls in the Inspector.
- **Animation export.** Turn the open folder, or a range of its frames, into a looping GIF, an MP4, or both, at
  whatever frame rate you set.
- **GIFs and video.** A GIF or video in the folder is one item, beside the still images. It plays when you land on
  it. The first frame of a GIF is shown immediately while the rest decode in the background. Pause it to zoom in
  and read pixel values on that frame. A timeline under the image shows the length, the current time and the frame.

## Dataset folder browser & precision wheel

Open any multi-folder dataset (or press **F** / click **Folders**) to browse subfolders on the left while
scrubbing frames on the slim rotary wheel on the right.

<img src="assets/browser-dial-demo.gif" alt="Browsing dataset subfolders on the left, filtering folders, and scrubbing frames with the redesigned rotary wheel" width="800">

- **Live folder filter & navigation.** Filter deeply nested datasets by name, jump up to the parent directory
  (**↑**), or refresh (**↻**) after generating new outputs. Selecting a folder immediately returns keyboard
  focus to the canvas so navigation and inspection shortcuts never stall.
- **Precision scroll wheel.** Scroll or drag the slim vertical wheel on the right to step through short folders
  frame-by-frame or sweep across hundreds of frames in one drag, with a vertical progress rail showing your
  position in the folder.

<img src="assets/folder-browser-and-dial.png" alt="Dataset folder browser on the left and redesigned precision rotary wheel on the right" width="800">

## Precision inspection

Press **I** (or click **Inspector**) to open the collapsible Precision Inspector panel while keeping the default
canvas minimal.

<img src="assets/precision-demo.gif" alt="Toggling the Precision Inspector, pinning pixels, drawing an ROI box with live histogram, isolating channels, and measuring with the Pixel Ruler" width="800">

- **Display controls.** Isolate **Original (RGB)**, **Grayscale**, **Red**, **Green**, **Blue**, or **Alpha**
  (when present), override label-mask detection (`Auto` / `Mask` / `Grayscale`), and adjust display scaling
  (`Full dtype`, `Auto min-max`, or manual `Min`/`Max` and `Gamma`) without altering underlying pixel values.
- **Pixel loupe & pinning.** Inspect `(x, y)`, normalized `(u, v)`, RGB, BGR, normalized `[0, 1]`, HEX, HSV,
  and LAB in a `5×5`, `9×9`, or `15×15` loupe. Press **P** to pin pixels for comparison, copy as Python/NumPy
  or JSON, or jump directly to any `(x, y)` coordinate.
- **ROI statistics & histogram.** View live per-channel `min`, `median`, `max`, `mean`, `std`, histogram, and
  mask top-value counts for the selected crop box (or the full image), and copy the region as a NumPy slice.

<img src="assets/precision-inspector.png" alt="Precision Inspector panel showing Display controls, 9x9 pixel loupe, RGB/BGR/HSV/LAB readout, pinned pixels, and live ROI histogram and statistics" width="800">

### Pixel ruler

Press **M** (or click **Ruler**) and drag between any two pixels to measure Euclidean distance in pixels,
`Δx`, `Δy`, and angle. Press **Esc** once to clear the measurement, and again to exit ruler mode.

<img src="assets/pixel-ruler.png" alt="Pixel Ruler measuring distance, delta-x, delta-y, and angle across a ringed planet" width="800">

## Crop multiple regions

<img src="assets/crop-demo.gif" alt="Drawing two boxes, resizing the second, saving both and opening each crop in Pixel Viewer" width="800">

1. Open a still image and press **B** or click **Crop**. This pauses the slideshow.
2. Drag to draw each box. **Shift-drag** to start inside another box. Drag a box to move it, or select it
   and drag a corner to resize it. The numbered labels show the output dimensions in pixels.
3. Choose **File → Save Crops…** (**⌘S** / **Ctrl+S**) and pick a folder. The viewer saves every box on the
   current image in drawing order, skipping filenames that already exist.

Boxes stay in memory as you browse the current folder. Save before changing folders or quitting.
The PNGs preserve the original 8- or 16-bit pixel values, including alpha and mask IDs. Grayscale mode,
mask colors, labels and grid lines only affect the display.

<details>
<summary>Example: two boxes on orbit.png and the resulting PNG files</summary>

<img src="assets/crop-boxes.png" alt="Pixel Viewer showing a 348 × 348 box around a blue planet and a 486 × 294 box around a ringed planet" width="800">

`orbit_crop_001.png` and `orbit_crop_002.png`:

<img src="assets/orbit_crop_001.png" alt="Blue planet crop" height="200"> <img src="assets/orbit_crop_002.png" alt="Ringed planet crop" height="200">

</details>

## Installation

Pixel Viewer is installed with [uv](https://docs.astral.sh/uv/), which also downloads a suitable Python for you.

**1. Install uv** (skip if you already have it):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**2. Install Pixel Viewer:**

```bash
uv tool install git+https://github.com/mustachemo/pixel-viewer
```

This gives you a `pixel-viewer` command in its own isolated environment, so it never conflicts with your
projects. If your shell cannot find the command afterwards, run `uv tool update-shell` once and open a new terminal.

<details>
<summary><b>Other ways to install</b></summary>

**A specific version** (any [release tag](https://github.com/mustachemo/pixel-viewer/releases)):

```bash
uv tool install git+https://github.com/mustachemo/pixel-viewer@v0.4.0
```

**From a release wheel** (no git needed):

```bash
uv tool install https://github.com/mustachemo/pixel-viewer/releases/download/v0.4.0/pixel_viewer-0.4.0-py3-none-any.whl
```

**Try it once without installing:**

```bash
uvx --from git+https://github.com/mustachemo/pixel-viewer pixel-viewer path/to/image.png
```

**With pipx instead of uv:**

```bash
pipx install git+https://github.com/mustachemo/pixel-viewer
```

</details>

**Update or remove:**

```bash
uv tool upgrade pixel-viewer
uv tool uninstall pixel-viewer
```

### Desktop app

You do not need a terminal to open Pixel Viewer.

**macOS.** Drag `Pixel Viewer.app` into Applications, then open it from Finder, Spotlight, or Launchpad. Drop an
image on the icon, or use Open With. A tagged GitHub release includes `PixelViewer-macOS.zip`. Unzip it and drag
the app across. The first time someone opens a downloaded copy, macOS may say it cannot be verified: right-click
the app, choose **Open**, then **Open** again. That is Gatekeeper. The app is not signed with an Apple Developer ID.

Build the app from this checkout (it lands in `dist/macos/Pixel Viewer.app` and `dist/PixelViewer-macOS.zip`):

```bash
uv run --with pyinstaller python packaging/build_macos_app.py --install
```

`--install` also copies it to `~/Applications`, replacing the previous copy.

**Linux.** `pixel-viewer --install` adds **Pixel Viewer** to the application menu. It does not take over the
default image viewer.

```bash
pixel-viewer --install          # after uv tool install, or any install that puts pixel-viewer on PATH
uv run pixel-viewer --install   # from a git checkout, so the menu entry follows this working tree
```

> [!NOTE]
> **Linux:** Qt needs the XCB cursor library. If the app fails to start with a `qt.qpa.plugin` error, install
> `libxcb-cursor0` (Debian/Ubuntu) or `xcb-util-cursor` (Fedora/Arch).

## Usage

```bash
pixel-viewer path/to/image.png          # open an image; ← / → browse its folder
pixel-viewer path/to/folder             # open the first image in a folder
pixel-viewer --gray path/to/image.png   # start in grayscale
pixel-viewer                            # open the window; drop a file or press Open
```

You can also drag an image or folder onto the window.

### Controls

| Keys | Action |
| --- | --- |
| **←** / **→** | Previous / next image in the folder |
| **Space** | Pause or play the open GIF or video. On a still image, play through the folder. The toolbar slider sets the time between images, from 0.1 s to 5 s |
| **Home** / **End** | First / last image |
| Drag outside crop mode, **W A S D** in either mode | Pan |
| **B** | Toggle crop mode on a still image |
| **M** | Toggle pixel ruler (Euclidean distance, Δx, Δy, angle) |
| **F** | Toggle dataset folder browser on the left |
| **I** | Toggle Precision Inspector panel |
| **P** | Pin hovered pixel to the Inspector comparison list |
| Drag in crop mode, **Shift** + drag | Draw, move or resize a box; hold Shift to draw inside a box |
| **Delete** / **Backspace**, **⌘Z** / **Ctrl+Z** | Delete the selected box, or undo the last crop edit |
| **Esc** | Cancel the current drag, clear the ruler, or exit the active tool |
| **⌘S** / **Ctrl+S** | Save the current image's boxes as separate PNGs in crop mode |
| Scroll, pinch, **+** / **−** | Zoom around the pointer |
| Scroll or drag the wheel on the right | Move through the folder, stills, GIFs and videos together. One notch is one file |
| **G** | Toggle original / grayscale |
| **C** | Find object: zoom to the non-background pixels |
| **R** | Fit to window |
| **H** or **?** | Show all shortcuts |
| **⌘O** / **Ctrl+O** | Open an image (**⇧⌘O** / **Ctrl+Shift+O** opens a folder) |
| **⌘E** / **Ctrl+E** | Export the open folder as a GIF or video |
| **Q**, **⌘Q** / **Ctrl+Q** | Quit |

### What appears as you zoom

| Zoom | Shows |
| --- | --- |
| Below 8× | The image |
| 8× and up | Pixel grid, plus an outline around the pixel under the pointer |
| 24× and up | Grayscale values |
| 32× and up | R, G and B values, colored red, green and blue |

The status bar shows the file and its size, the position in the folder (for example `12 / 1020`), the view mode,
the zoom level and the coordinates of the pixel under the pointer.

### Export a GIF or video

With a folder open, choose **File → Export Animation…** (**⌘E** / **Ctrl+E**). Pick the first and last frame, the
frame rate, and whether to write a looping GIF, an MP4, or both. Frames are saved in the same order as **←** / **→**.
Color images stay in color. Label masks use the same colors as the viewer. GIF delays step by 10 ms, so 24 fps is
stored as 40 ms and plays at 25 fps. Video uses H.264 when this machine can encode it, and MPEG-4 otherwise.

### Masks

If an image's B, G and R channels are identical (as in many exported masks), it is shown as a single channel.
Unsigned images with at most 64 distinct values are treated as **label masks**. Each ID is painted with a fixed
color, so part 7 is the same color in every frame, and each cell shows the raw ID.

## How it works

- **`images.py`** decodes images with OpenCV and prepares display buffers. `ImageFolder` keeps the current image
  and its two neighbours on each side decoded ahead of time on background threads.
- **`canvas.py`** is a custom Qt widget. It draws only the visible (and changed) region, uses nearest-neighbour
  scaling so pixels stay square, snaps to whole zoom levels so the grid stays crisp, and caches rendered number
  glyphs.
- **`inspector.py`** computes pixel color-space conversions (HSV, LAB, HEX), ROI statistics and histograms,
  and renders the collapsible Precision Inspector panel.
- **`export.py`** writes crops from the original pixels or exports a folder of frames to a looping GIF or MP4.
- **`browser.py`** renders the cached, filterable left-hand dataset folder tree with parent navigation.
- **`dial.py`** is the precision rotary scroll wheel that rolls through every file in the open folder.
- **`media.py`** plays one GIF or video, one frame at a time, as a normal image.
- **`app.py`** holds the window, native menus with shortcuts, dialogs and the command-line entry point.
- **`install_desktop.py`** writes the macOS `.app` and the Linux `.desktop` entry for `pixel-viewer --install`.

## Development

```bash
git clone https://github.com/mustachemo/pixel-viewer
cd pixel-viewer
uv sync                                  # create .venv with runtime and dev dependencies
uv run pixel-viewer path/to/image.png    # run from source
uv run pixel-viewer --install            # clickable app for this checkout
uv run pytest --cov=pixel_viewer         # tests (rendered off-screen, no display needed)
uvx ruff check src tests && uvx ruff format src tests
```

### Releasing

1. Update `version` in `pyproject.toml` and add a section to [`CHANGELOG.md`](CHANGELOG.md).
2. Commit, then tag and push:

   ```bash
   git tag v0.4.0
   git push origin main v0.4.0
   ```

3. The [release workflow](.github/workflows/release.yml) runs the tests, builds the wheel and source archive, and
   publishes a GitHub release with both attached.

## Contributing

Issues and pull requests are welcome. Please run the tests and `ruff` before opening a pull request, and
describe what you changed and why.

## License

[MIT](LICENSE) © 2026 Mohamed Hasan
