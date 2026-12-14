# Pixel Viewer Roadmap

Vision: **ImageJ's analytical capabilities with the speed and simplicity of a native image viewer**, built for computer vision engineers inspecting pixels, masks, and datasets without opening a notebook.

Each phase ships as its own minor release after verification and documentation updates.

---

## Planned Releases

- **v0.3.0 — Phase 1: Precision Inspection** *(next — see `tests/plan.md`)*
  - Mask color collision fix, consistent 16-bit display scaling, and overridable mask detection.
  - Collapsible Pixel Inspector (RGB/BGR/HSV/LAB/HEX/alpha, normalized coords, loupe, pin pixels, copy as Python/NumPy/JSON, jump to `(x, y)`).
  - Region-of-Interest (ROI) statistics, live histogram, unique/saturated/NaN counts, and Copy as NumPy slice.
  - Non-destructive channel isolation (`R`, `G`, `B`, `A`) and display range (`min`/`max`/gamma).
  - Pixel ruler (`M`) for distance, `Δx`/`Δy`, and angle.

---

## v0.4.0 — Phase 2: Synchronized Image Comparison

- **Multi-view layouts:** Side-by-side (2-up and 4-up) with synchronized zoom, pan, and crosshair cursor across all panes.
- **Swipe comparison:** Draggable vertical/horizontal divider between two overlapping images.
- **Blink comparison:** Hold a key to toggle rapidly between image A and image B at the exact same pixel coordinates.
- **Difference heatmap:** Per-pixel absolute/signed difference with configurable scale and colormap.
- **Comparison metrics:** Global and ROI-scoped MAE, MSE, PSNR, and SSIM readouts.
- **Synchronized folder navigation:** Open parallel dataset folders (e.g., `original/`, `ground_truth/`, `predictions/`) and step through matching frames together with `←` / `→`.

---

## v0.5.0 — Phase 3: CV-Specific Workflows

### Segmentation & Mask Evaluation
- Overlay a segmentation mask on its source image with adjustable opacity.
- Display modes: filled mask, contours only, or filled + contours.
- Interactive class legend (class names, IDs, colors, pixel counts) with per-class toggle and click-to-isolate.
- Connected-component inspection (click a region to inspect its class, area, and bounding box).
- Prediction vs. ground-truth mask comparison: TP/FP/FN overlay plus per-class IoU, Dice, precision, and recall.

### Scientific & Tensor Formats
- Load `.npy` / `.npz` NumPy arrays and `.exr` floating-point renders.
- Multichannel TIFF and arbitrary tensor channel selection.
- Dedicated visualizations for depth maps, surface normals, confidence/probability maps, and optical flow.
- Colormaps (Viridis, Turbo, Inferno, Magma, etc.), linear/log scaling, NaN/Inf highlighting, and a calibrated numerical colorbar.

### Extended Cropping & Annotations
- Fixed-size crop presets (`224×224`, `512×512`, `640×640`) and locked aspect ratios.
- Exact numerical coordinate editor for boxes.
- Apply the same ROI across an entire folder (batch crop).
- Save/reload bounding boxes and export coordinates as YOLO, COCO, Pascal VOC, or JSON.

---

## v0.6.0 — Phase 4: Dataset Engineering & Video

### Dataset Quality Control
- Fast keyboard triage: accept, reject, flag, and bookmark images with a lightweight local review file (resume where you left off, no DB required).
- Filter by resolution, format, bit depth, or review status.
- Automated checks: corrupted files, blank/constant images, exact/near duplicates, blurry/overexposed frames, and missing image–mask pairs.
- Export flagged filenames and reasons to CSV or JSON.

### Image Processing Sandbox
- Non-destructive interactive preview for binary thresholding, Canny edges, Gaussian blur, morphology (erode/dilate), connected components, histogram equalization/CLAHE, and flood fill.
- **Copy as Python code:** export the current OpenCV call with exact slider parameters.

### Frame-Level Video Inspection
- Single-frame stepping, jump to frame number, and playback speed from `0.1×` to `10×`.
- Save current frame or extract a frame range as lossless PNGs.
- Consecutive-frame diff, temporal pixel-value plots, and persistent ROI inspection across video frames.

---

## Non-Goals (Keeping Pixel Viewer Fast & Focused)

- No full photo-editing suite (layers, brushes, clone stamps).
- No heavyweight annotation server, cloud sync, accounts, or mandatory project setup.
- No heavy ML runtime dependencies (PyTorch/TensorFlow) required to install or launch.
- Keep the default canvas uncluttered: advanced tools live in collapsible panels, contextual modes, and keyboard shortcuts.
