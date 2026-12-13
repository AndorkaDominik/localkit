# The Toolbox

A desktop workspace for compressing videos and images, organizing PDFs, and downloading YouTube video and audio. Built with Python, Tkinter and ttkbootstrap, with grouped sidebar navigation and a shared output folder.

## Tools

| Tool | What it does |
| --- | --- |
| Video compressor | Batch-compress MP4 files with FFmpeg, presets and an optional target size. |
| Image compressor | Optimize batches of images; choose JPEG, PNG, WebP or the original supported format. |
| PDF compressor | Reduce a PDF toward a requested size using PyMuPDF. |
| PDF organizer | Merge documents, preview pages, delete or reorder selections, and undo changes. |
| YouTube downloader | Download video or audio with a selectable resolution. |
| Channel playlists | Browse public playlists and download individual videos or a complete playlist. |
| Queue manager | Inspect recent job events, results and errors. |
| Presets | Save default compression and download settings. |
| Health check | Check executables, Python integrations, output-folder access and YouTube connectivity. |

Local file tools work offline after their dependencies are installed. Downloads, channel thumbnails and the connectivity check use the network. The app fetches the configured channel's public playlists on startup.

## Requirements

- Python **3.10+**, including Tkinter. The current development checks run on Windows with Python 3.14.
- **Windows** is the supported desktop target: the launcher and output-file actions use Windows facilities. Other operating systems have not been verified.
- **FFmpeg and ffprobe** for video compression and full download/conversion support.
- Python packages are declared in [`pyproject.toml`](pyproject.toml) and installed by the commands below.

PDF tools use PyMuPDF directly; Ghostscript is not required.

## Install

From a checkout of this repository, open PowerShell in the project directory:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

The editable install lets changes inside `src/` take effect without reinstalling. The existing requirements-file workflow also works: `py -m pip install -r requirements.txt` installs the project and its dependencies in the selected Python environment.

Install FFmpeg separately. The [official FFmpeg download page](https://ffmpeg.org/download.html) links Windows builds. Put `ffmpeg.exe` and `ffprobe.exe` on `PATH`, or select `ffmpeg.exe` using **FFmpeg setup** in the application. Keeping `ffprobe.exe` beside it lets the app discover both. In a source checkout, `ffmpeg.exe` beside `comp.py` is also detected.

## Run

```powershell
.\.venv\Scripts\python.exe -m toolbox
```

You can also double-click **`run.vbs`**. It starts in the project directory and uses `.venv` when available. After installation, the environment's **`toolbox`** command is another entry point. The original **`py comp.py`** launcher is retained for compatibility; its selected interpreter needs the dependencies installed.

## Using the workspace

1. Choose an output folder from the bar at the bottom of the workspace.
2. Select a tool from the sidebar and adjust its settings.
3. Add files with the button, click the drop area, or drag files onto it. Video and image compression start when files are added; PDF compression starts with **Compress PDF**.
4. Follow progress in the workspace. **Open** opens a completed file; **Download** reveals it in Explorer, and **Download All** opens the shared output folder when jobs have finished.

The PDF compressor has its own output-folder field. The PDF organizer asks for a destination when saving.

### Compression behavior

- **Video:** MP4 input, presets for quality, size or speed, and a best-effort target mode. FFmpeg and ffprobe must be available.
- **Images:** JPG/JPEG, PNG, WebP, BMP, TIFF and single-frame GIF. BMP/TIFF/GIF become PNG when keeping the original format. JPEG flattens transparency onto white. Animated and multi-page images are rejected. Image settings are captured when a file is added.
- **Image presets:** Quality (95, up to 4096 px), Balanced (82, 2560 px), Small Size (65, 1600 px), Fast (80, 2560 px). Aspect ratio is preserved and images are not enlarged. PNG encoding is lossless, but resizing changes image pixels.
- **Target size:** very small targets may require quality or resolution reductions. A result can exceed the requested size; the app reports the best result it could achieve.
- **Naming:** local compression creates separate output files and avoids overwriting existing names. **Keep original filename** omits the image `_compressed` suffix; collisions receive a numeric suffix.

### PDF organizer

Add PDFs in the desired order. Click thumbnails to select pages; double-click for a larger preview. Use **Delete selected**, **Move earlier**, **Move later**, **Select all**, **Deselect**, and **Undo** to arrange the document, then **Save merged PDF**.

Source PDFs cannot be overwritten by the organizer. Invalid, empty and password-protected inputs are rejected individually. Export preserves page content without rasterizing it; document-level features such as bookmarks and digital signatures are not carried over.

### Settings

Settings remain in **`~/.offline_mp4_compressor.json`**, preserving compatibility with earlier versions. This includes executable paths, the shared output folder and saved defaults. Presets affect new jobs; changing defaults does not reconfigure already-running jobs.

## Project layout

```text
.
├── pyproject.toml          # Package metadata, dependencies and entry point
├── requirements.txt       # Compatibility installer for this project
├── comp.py                # Compatibility launcher
├── run.vbs                # Windows launcher
├── src/
│   └── toolbox/
│       ├── __main__.py    # python -m toolbox
│       ├── app.py         # Application state, initialization and main()
│       ├── constants.py   # Presets, resolutions and default paths
│       ├── dependencies.py
│       ├── features/
│       │   ├── video.py
│       │   ├── images.py
│       │   ├── image_compression.py  # Image processing without GUI code
│       │   ├── pdf.py
│       │   ├── pdf_assembly.py       # PDF assembly model and export
│       │   ├── pdf_organizer.py      # Visual page organizer
│       │   ├── youtube.py
│       │   ├── playlists.py
│       │   ├── jobs.py
│       │   ├── presets.py
│       │   └── system.py
│       └── ui/
│           ├── layout.py  # Shared shell construction and scrolling
│           └── theme.py   # Theme, navigation and reusable UI elements
└── tests/                 # Unit and desktop integration tests
```

`ToolboxApp` owns one application's state. Feature classes provide the callbacks and workspace construction for each tool; shared behavior is composed in `app.py`. Imports do not open a window. The image compression engine and PDF assembly model can be exercised independently of the desktop UI.

When adding a feature, keep its behavior in a dedicated module, connect its workspace in `app.py` and `ui/layout.py`, and add tests under `tests/`. Declare new dependencies in `pyproject.toml`.

For development tools, install `python -m pip install -e ".[dev]"`. Run `python -m ruff check src tests comp.py` for lint checks and `python -m ruff format src tests comp.py` to format the code.

## Tests

After the editable install:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests cover PDF assembly/export, feature behavior, sidebar navigation at two window sizes, settings persistence across navigation, and a real image compression job. Desktop integration tests need an unlocked graphical session and are skipped when no display is available. Tests use temporary files and disable startup channel fetching; they do not download real YouTube media.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `No module named toolbox` | Run `python -m pip install -e .` with the same interpreter used to launch the app. |
| FFmpeg missing / video jobs fail | Select the executable in **FFmpeg setup** and keep ffprobe beside it, or add both to `PATH`. |
| Drag and drop unavailable | Install dependencies in the launching environment; file-picker buttons remain available. |
| PDF or image dependency missing | Re-run the project installation in the correct Python environment. |
| Download fails | Inspect the job error and run **Health check**. Check network access and whether the content is public. |
| Window does not open through `run.vbs` | Run `python -m toolbox` in a terminal to see the startup error. |

The application has a built-in ttk theme fallback if ttkbootstrap is unavailable.
