# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.4.0] - 2026-12-14

![Dataset folder browser and redesigned precision scroll wheel demo](https://raw.githubusercontent.com/mustachemo/pixel-viewer/v0.4.0/assets/browser-dial-demo.gif)

### Added

- **Dataset folder browser (`F` or View → Folders).** Opening a dataset folder with subfolders automatically
  lists every branch containing viewable images, GIFs, or videos on the left, complete with muted file-count
  badges, live substring folder filtering (`Filter folders…`), **Up (`↑`)** parent navigation, and
  **Refresh (`↻`)** controls.
- **Redesigned precision scroll wheel.** Replaced the wide corrugated wheel with a slim (`56px`), recessed
  anodized rotary dial featuring 3D cylindrical perspective tick projection, hover/active bezel feedback, an
  amber center reticle, and a vertical progress rail.

![Dataset folder browser on the left and redesigned precision rotary wheel on the right](https://raw.githubusercontent.com/mustachemo/pixel-viewer/v0.4.0/assets/folder-browser-and-dial.png)

### Fixed

- Fixed double folder-selection signal emission when clicking items in the left folder tree.
- Fixed keyboard focus stealing after clicking a folder in the tree so canvas shortcuts (`←`/`→`, `W A S D`,
  `Space`, `B`, `M`, `I`, `P`) keep working immediately.
- Fixed stale canvas, dial, and clip state remaining on screen when opening a parent dataset folder that has
  only subfolders.
- Cached per-folder viewable counts and short-circuited subtree scans using `os.scandir` to keep large dataset
  trees responsive.

## [0.3.0] - 2026-12-14

![Precision Inspector, channel isolation, ROI histogram, and Pixel Ruler demo](https://raw.githubusercontent.com/mustachemo/pixel-viewer/v0.3.0/assets/precision-demo.gif)

### Added

- **Collapsible Precision Inspector (`I` or View → Inspector).** Hidden by default so the canvas stays minimal.
  Includes a magnified pixel loupe (`5×5`, `9×9`, `15×15`), live `(x, y)` and normalized `(u, v)`, RGB, BGR,
  normalized `[0, 1]`, HEX, HSV, LAB, alpha, and mask ID readouts.
- **Pin & Copy (`P`).** Pin hovered pixels into a comparison list, copy pixel readouts as Python/NumPy or JSON,
  and jump directly to any `(x, y)` coordinate.
- **ROI Statistics & Histogram.** Live per-channel `min`, `median`, `max`, `mean`, `std`, 256-bin histogram,
  and mask top-value counts for the selected crop box (or the full image), with **Copy Slice**
  (`image[y0:y1, x0:x1]`).
- **Channel isolation & non-destructive display scaling.** Switch between `Original (RGB)`, `Grayscale`, `Red`,
  `Green`, `Blue`, and `Alpha` (when present), override label-mask detection (`Auto` / `Mask` / `Grayscale`),
  and adjust display range (`Full dtype`, `Auto min-max`, or manual `Min`/`Max` and `Gamma`) without modifying
  raw pixel readouts or saved crops.
- **Pixel Ruler (`M`).** Click-drag between any two pixels to measure Euclidean distance (px), `Δx`, `Δy`, and
  angle; press `Esc` to clear or exit.

![Precision Inspector with ROI histogram and loupe](https://raw.githubusercontent.com/mustachemo/pixel-viewer/v0.3.0/assets/precision-inspector.png)

![Pixel Ruler measuring distance and angle](https://raw.githubusercontent.com/mustachemo/pixel-viewer/v0.3.0/assets/pixel-ruler.png)

### Changed

- 16-bit and float images now use full-dtype scaling by default instead of per-image min-max stretching so
  brightness remains directly comparable across frames.

### Fixed

- Fixed label-mask color collisions for IDs `0..255` using a coprime hue step (`47`) so distinct mask IDs
  never share a color.
- Preserved alpha channels separately on loaded images without changing `values` shape or breaking RGB/mask
  workflows.

## [0.2.0] - 2026-12-14

### Added

- Multi-box cropping on still images (**B** to toggle crop mode, **Shift+drag** to draw inside a box,
  **Delete/Backspace** to remove, **Cmd/Ctrl+Z** to undo, **Cmd/Ctrl+S** to save each box as a separate
  lossless PNG preserving 8/16-bit depth, alpha, and mask IDs without overwriting existing files).
- Export the open folder, or a frame range, as a looping GIF and/or an MP4 at a chosen frame rate
  (File → Export Animation, Ctrl+E).
- `pixel-viewer --install` adds a clickable macOS app in `~/Applications` or a Linux application-menu
  entry. The macOS app accepts images dropped on its icon or opened with Open With.
- A standalone `Pixel Viewer.app` can be dragged into Applications. Tagged releases attach
  `PixelViewer-macOS.zip`. Build it locally with `python packaging/build_macos_app.py`.
- Play through the open folder with Space, or the Play button. A slider sets the delay between images
  from 0.1 s to 5 s. Playback loops back to the first image.
- A scroll wheel on the right of the window. It rolls through every file in the folder, stills, GIFs and videos.
  One notch is one file, and a drag can jump through a long folder.
- GIFs and videos sit in the folder with still images. Landing on one plays it; pausing keeps zoom and pixel
  values on the current frame. A timeline shows the length, the current time and the frame number. A GIF shows
  its first frame immediately and decodes the rest in the background.

### Changed

- Dark window chrome, a launch screen with Open buttons, and an application icon. Launching with no
  path shows that screen instead of a file dialog.
- Opening a folder with no supported images explains the problem on the launch screen. The window stays
  clickable, including when Pixel Viewer is started from a terminal.

### Fixed

- Stop the slideshow timer when scrubbing with the dial, switching to a single-file folder, or entering
  crop mode.

## [0.1.0] - 2026-09-24

### Added

- Zoomable canvas with a pixel grid from 8× and per-pixel values from 24× (grayscale) or 32× (R, G, B).
- Color-coded R, G and B values, and black or white grayscale values chosen for contrast with each cell.
- Original / grayscale toggle, fit to window, and "find object" zoom to the non-background pixels.
- Label-mask detection: masks with replicated channels collapse to one channel, and each part ID gets a fixed color.
- Folder browsing with ← / →, Home and End, keeping zoom and position, with neighbouring images decoded in the
  background.
- Zoom with the scroll wheel, trackpad pinch or + / −, always around the pointer; pan by dragging or with W A S D.
- Native menus, toolbar, status bar (file, size, position in folder, mode, zoom, pixel under the pointer),
  shortcuts dialog, open dialogs and drag-and-drop.
- `pixel-viewer` command with `--gray` and `--version`.

[Unreleased]: https://github.com/mustachemo/pixel-viewer/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/mustachemo/pixel-viewer/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/mustachemo/pixel-viewer/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/mustachemo/pixel-viewer/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/mustachemo/pixel-viewer/releases/tag/v0.1.0
