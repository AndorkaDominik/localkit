import tkinter as tk
from tkinter import filedialog, ttk, messagebox
import subprocess
import threading
import shutil
import os
import json
import queue
import io
from pdf_organizer import PDFOrganizer
import urllib.request
import urllib.parse
from datetime import datetime
from pathlib import Path

try:
    from PIL import Image, ImageTk, ImageOps
    PIL_AVAILABLE = True
except ImportError:
    Image = None
    ImageTk = None
    ImageOps = None
    PIL_AVAILABLE = False

try:
    import yt_dlp
    YTDLP_AVAILABLE = True
except ImportError:
    yt_dlp = None
    YTDLP_AVAILABLE = False

try:
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    PYMUPDF_AVAILABLE = True
except ImportError:
    fitz = None
    PYMUPDF_AVAILABLE = False

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND_AVAILABLE = True
except ImportError:
    DND_FILES = None
    TkinterDnD = None
    DND_AVAILABLE = False


CONFIG_PATH = Path.home() / ".offline_mp4_compressor.json"
ffmpeg_path = None
tasks = {}
task_counter = 0
ui_queue = queue.Queue()
yt_download_running = False
channel_fetch_running = False
channel_playlists = []
channel_videos = []
channel_batch_running = False
channel_thumb_labels = {}
channel_thumb_images = {}
CHANNEL_THUMBNAIL_SIZE = (280, 158)
queue_event_log = []
MAX_QUEUE_EVENTS = 500


def load_config():
    if not CONFIG_PATH.exists():
        return {}
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(config):
    CONFIG_PATH.write_text(json.dumps(config, indent=2), encoding="utf-8")


def get_config_value(key, default=""):
    return load_config().get(key, default)


def set_config_value(key, value):
    data = load_config()
    data[key] = value
    save_config(data)


def set_global_status(msg, color="#c8c8c8"):
    status_label.config(text=msg, foreground=color)


def resolve_ffmpeg():
    global ffmpeg_path

    if ffmpeg_path and Path(ffmpeg_path).exists():
        return ffmpeg_path

    configured = get_config_value("ffmpeg_path", "")
    if configured and Path(configured).exists():
        ffmpeg_path = configured
        return ffmpeg_path

    local_ffmpeg = Path(__file__).with_name("ffmpeg.exe")
    if local_ffmpeg.exists():
        ffmpeg_path = str(local_ffmpeg)
        return ffmpeg_path

    path_ffmpeg = shutil.which("ffmpeg")
    if path_ffmpeg:
        ffmpeg_path = path_ffmpeg
        return ffmpeg_path

    return ""


def resolve_ffprobe(ffmpeg_executable):
    sibling = Path(ffmpeg_executable).with_name("ffprobe.exe")
    if sibling.exists():
        return str(sibling)
    return shutil.which("ffprobe") or ""


def resolve_ghostscript():
    configured = get_config_value("ghostscript_path", "")
    if configured and Path(configured).exists():
        return configured

    for executable in ("gswin64c", "gswin32c", "gs"):
        found = shutil.which(executable)
        if found:
            return found

    program_files = [
        os.environ.get("ProgramFiles", ""),
        os.environ.get("ProgramFiles(x86)", ""),
    ]
    for base in program_files:
        if not base:
            continue
        gs_root = Path(base) / "gs"
        if not gs_root.exists():
            continue
        for version_dir in sorted(gs_root.glob("gs*"), reverse=True):
            for executable in ("gswin64c.exe", "gswin32c.exe"):
                candidate = version_dir / "bin" / executable
                if candidate.exists():
                    return str(candidate)
    return ""


def choose_ghostscript():
    selected = filedialog.askopenfilename(
        title="Select Ghostscript executable",
        filetypes=[("Ghostscript", "gswin64c.exe"), ("Executable", "*.exe")]
    )
    if selected:
        set_config_value("ghostscript_path", selected)
        set_global_status("Ghostscript path saved.", "#7CFC00")


def unique_pdf_output_path(base_dir, stem):
    candidate = Path(base_dir) / f"{stem}_compressed.pdf"
    if not candidate.exists():
        return candidate
    idx = 1
    while True:
        candidate = Path(base_dir) / f"{stem}_compressed_{idx}.pdf"
        if not candidate.exists():
            return candidate
        idx += 1


def compress_pdf_with_target(src_path, output_path, target_bytes, progress_callback=None):
    if not PYMUPDF_AVAILABLE:
        raise RuntimeError("PyMuPDF is missing. Run: py -m pip install PyMuPDF")

    settings = (
        ("native", None, 90),
        ("150 dpi", 150 / 72, 82),
        ("120 dpi", 120 / 72, 72),
        ("96 dpi", 96 / 72, 62),
    )
    best_path = None
    best_size = None
    source_document = fitz.open(str(src_path))
    for index, (label, scale, quality) in enumerate(settings, start=1):
        attempt_path = output_path.parent / f".{output_path.stem}.pdf_pass_{index}.pdf"
        try:
            if scale is None:
                source_document.save(
                    str(attempt_path),
                    garbage=4,
                    deflate=True,
                    clean=True,
                    pretty=False,
                )
            else:
                compressed_document = fitz.open()
                matrix = fitz.Matrix(scale, scale)
                for page in source_document:
                    pixmap = page.get_pixmap(matrix=matrix, alpha=False)
                    image_bytes = pixmap.tobytes("jpeg", jpg_quality=quality)
                    new_page = compressed_document.new_page(
                        width=page.rect.width,
                        height=page.rect.height,
                    )
                    new_page.insert_image(page.rect, stream=image_bytes)
                compressed_document.save(str(attempt_path), garbage=4, deflate=True)
                compressed_document.close()
        except Exception as ex:
            try:
                attempt_path.unlink(missing_ok=True)
            except Exception:
                pass
            if index == len(settings):
                raise RuntimeError(str(ex) or "PDF compression failed") from ex
            continue

        if attempt_path.exists():
            size_now = attempt_path.stat().st_size
            if best_size is None or size_now < best_size:
                if best_path:
                    best_path.unlink(missing_ok=True)
                best_path = attempt_path
                best_size = size_now
            else:
                attempt_path.unlink(missing_ok=True)

        if progress_callback:
            progress_callback(index * 25)
        if best_size and best_size <= target_bytes:
            break

    source_document.close()
    if not best_path or best_size is None:
        raise RuntimeError("PDF compression produced no output.")
    if output_path.exists():
        output_path.unlink(missing_ok=True)
    best_path.replace(output_path)
    return {
        "output": output_path,
        "best_size": best_size,
        "target_bytes": target_bytes,
        "met_target": best_size <= target_bytes,
    }


def choose_pdf_file():
    selected = filedialog.askopenfilename(
        title="Select PDF file",
        filetypes=[("PDF files", "*.pdf")]
    )
    if selected:
        pdf_input_var.set(selected)


def on_pdf_drop(event):
    paths = normalize_dropped_paths(event.data)
    pdf_paths = [path for path in paths if Path(path).suffix.lower() == ".pdf"]
    if not pdf_paths:
        pdf_status_var.set("Drop a PDF file here.")
        return
    pdf_input_var.set(pdf_paths[0])
    pdf_status_var.set(f"Selected: {Path(pdf_paths[0]).name}")


def choose_pdf_output_folder():
    selected = filedialog.askdirectory(title="Select PDF output folder")
    if selected:
        pdf_output_dir_var.set(selected)


def start_pdf_compression():
    source = Path(pdf_input_var.get().strip())
    if not source.exists() or source.suffix.lower() != ".pdf":
        pdf_status_var.set("Select a valid PDF file.")
        return
    try:
        target_mb = float(pdf_target_mb_var.get().strip().replace(",", "."))
        if target_mb <= 0:
            raise ValueError
    except ValueError:
        pdf_status_var.set("Target size must be greater than 0 MB.")
        return

    pdf_compress_btn.config(state="disabled")
    pdf_progress["value"] = 0
    pdf_status_var.set("Compressing PDF...")
    threading.Thread(
        target=pdf_compression_worker,
        args=(source, int(target_mb * 1024 * 1024)),
        daemon=True,
    ).start()


def pdf_compression_worker(source, target_bytes):
    try:
        out_dir = Path(pdf_output_dir_var.get().strip()) if pdf_output_dir_var.get().strip() else Path.home() / "Desktop"
        out_dir.mkdir(parents=True, exist_ok=True)
        output_path = unique_pdf_output_path(out_dir, source.stem)
        result = compress_pdf_with_target(
            source,
            output_path,
            target_bytes,
            progress_callback=lambda pct: ui_queue.put(("pdf_progress", pct)),
        )
        ui_queue.put(("pdf_done", result))
    except Exception as ex:
        ui_queue.put(("pdf_error", str(ex)))


def choose_ffmpeg():
    global ffmpeg_path
    selected = filedialog.askopenfilename(
        title="Select ffmpeg executable",
        filetypes=[("FFmpeg Executable", "ffmpeg.exe"), ("Executable", "*.exe")]
    )
    if selected:
        ffmpeg_path = selected
        set_config_value("ffmpeg_path", selected)
        set_global_status("FFmpeg path saved.", "#7CFC00")


def choose_output_folder():
    selected = filedialog.askdirectory(title="Select output folder")
    if selected:
        output_dir_var.set(selected)
        set_config_value("output_dir", selected)
        set_global_status("Output folder saved.", "#7CFC00")


def normalize_dropped_paths(raw_path):
    values = root.tk.splitlist(raw_path)
    cleaned = [v.strip("{}").strip() for v in values if v.strip()]
    return cleaned


def unique_output_path(base_dir, stem):
    candidate = Path(base_dir) / f"{stem}_compressed.mp4"
    if not candidate.exists():
        return candidate
    idx = 1
    while True:
        candidate = Path(base_dir) / f"{stem}_compressed_{idx}.mp4"
        if not candidate.exists():
            return candidate
        idx += 1


def get_duration_seconds(input_file, ffprobe_executable):
    if not ffprobe_executable:
        return 0.0
    cmd = [
        ffprobe_executable, "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nokey=1:noprint_wrappers=1",
        str(input_file)
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(result.stdout.strip())
    except Exception:
        return 0.0


def format_bytes_human(size_bytes):
    value = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{size_bytes} B"


def get_compression_target_bytes():
    if "extreme_mode_var" not in globals() or not extreme_mode_var.get():
        return 0, None

    raw = ""
    if "target_size_mb_var" in globals():
        raw = target_size_mb_var.get().strip()

    if not raw:
        return None, "Brutal mode is ON, set a target size in MB."

    try:
        target_mb = float(raw.replace(",", "."))
    except ValueError:
        return None, "Target size must be a number (MB)."

    if target_mb <= 0:
        return None, "Target size must be greater than 0 MB."

    return int(target_mb * 1024 * 1024), None


def build_compression_passes(base_preset, use_brutal_mode):
    base = {
        "scale": int(base_preset["scale"]),
        "crf": int(base_preset["crf"]),
        "preset": str(base_preset["preset"]),
        "audio_k": int(base_preset["audio_k"]),
        "vcodec": "libx264",
    }

    passes = [base]
    if use_brutal_mode:
        max_scale = max(240, int(base["scale"]))

        def s(limit):
            return min(max_scale, limit)

        passes.extend([
            {"scale": s(1280), "crf": min(36, base["crf"] + 4), "preset": "slow", "audio_k": max(64, min(base["audio_k"], 96)), "vcodec": "libx264"},
            {"scale": s(960), "crf": min(40, base["crf"] + 8), "preset": "slow", "audio_k": 64, "vcodec": "libx264"},
            {"scale": s(720), "crf": min(44, base["crf"] + 12), "preset": "slow", "audio_k": 48, "vcodec": "libx264"},
            {"scale": s(540), "crf": min(48, base["crf"] + 15), "preset": "slower", "audio_k": 40, "vcodec": "libx264"},
            {"scale": s(480), "crf": 50, "preset": "slower", "audio_k": 32, "vcodec": "libx264"},
            {"scale": s(480), "crf": 32, "preset": "slow", "audio_k": 32, "vcodec": "libx265"},
            {"scale": s(360), "crf": 36, "preset": "slow", "audio_k": 24, "vcodec": "libx265"},
            {"scale": s(240), "crf": 40, "preset": "slow", "audio_k": 24, "vcodec": "libx265"},
        ])

    deduped = []
    seen = set()
    for item in passes:
        key = (item["scale"], item["crf"], item["preset"], item["audio_k"], item["vcodec"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)

    return deduped


def run_compression_pass(ffmpeg_executable, src_path, out_path, duration, params, progress_callback=None, progress_weight=1.0, progress_offset=0.0):
    cmd = [
        ffmpeg_executable, "-y", "-v", "error", "-i", str(src_path),
        "-vf", f"scale=min({params['scale']}\\,iw):-2",
        "-c:v", params["vcodec"], "-crf", str(params["crf"]), "-preset", params["preset"],
        "-c:a", "aac", "-b:a", f"{params['audio_k']}k", "-ac", "2",
        "-movflags", "+faststart",
        "-progress", "pipe:1", "-nostats",
        str(out_path)
    ]

    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    last_lines = []
    for raw_line in process.stdout:
        line = raw_line.strip()
        if not line:
            continue

        if "=" in line:
            key, value = line.split("=", 1)
            if key == "out_time_ms" and duration > 0 and progress_callback:
                try:
                    sec = float(value) / 1_000_000.0
                    pass_pct = max(0.0, min(100.0, (sec / duration) * 100.0))
                    overall = progress_offset + (pass_pct / 100.0) * progress_weight
                    progress_callback(max(0.0, min(100.0, overall)))
                except ValueError:
                    pass
            elif key == "progress" and value == "end" and progress_callback:
                progress_callback(max(0.0, min(100.0, progress_offset + progress_weight)))
        else:
            last_lines.append(line)
            if len(last_lines) > 8:
                last_lines.pop(0)

    rc = process.wait()
    if progress_callback:
        progress_callback(max(0.0, min(100.0, progress_offset + progress_weight)))
    return rc, last_lines


def compress_with_strategy(src_path, output_path, progress_callback=None, status_callback=None):
    ffmpeg_executable = resolve_ffmpeg()
    if not ffmpeg_executable:
        raise RuntimeError("Set ffmpeg.exe first.")

    target_bytes, target_error = get_compression_target_bytes()
    if target_error:
        raise RuntimeError(target_error)

    use_brutal_mode = bool(target_bytes and target_bytes > 0)
    preset = get_selected_compress_preset()
    passes = build_compression_passes(preset, use_brutal_mode)
    duration = get_duration_seconds(src_path, resolve_ffprobe(ffmpeg_executable))

    best_path = None
    best_size = None
    best_idx = -1
    errors = []

    total = len(passes)
    for idx, params in enumerate(passes, start=1):
        if status_callback:
            codec = params["vcodec"].replace("lib", "").upper()
            status_callback(f"Pass {idx}/{total} ({codec}, CRF {params['crf']}, {params['scale']}p)")

        attempt_path = output_path.parent / f".{output_path.stem}.pass_{idx}{output_path.suffix}"
        weight = 100.0 / total
        offset = (idx - 1) * weight
        rc, last_lines = run_compression_pass(
            ffmpeg_executable,
            src_path,
            attempt_path,
            duration,
            params,
            progress_callback=progress_callback,
            progress_weight=weight,
            progress_offset=offset,
        )

        if rc != 0 or not attempt_path.exists():
            details = " | ".join(last_lines) if last_lines else f"Pass {idx} failed"
            errors.append(details)
            try:
                attempt_path.unlink(missing_ok=True)
            except Exception:
                pass
            continue

        size_now = attempt_path.stat().st_size
        if status_callback:
            status_callback(f"Pass {idx}/{total}: {format_bytes_human(size_now)}")

        if best_size is None or size_now < best_size:
            if best_path and best_path.exists():
                try:
                    best_path.unlink(missing_ok=True)
                except Exception:
                    pass
            best_path = attempt_path
            best_size = size_now
            best_idx = idx
        else:
            try:
                attempt_path.unlink(missing_ok=True)
            except Exception:
                pass

        if target_bytes and size_now <= target_bytes:
            break

    if not best_path or best_size is None:
        if errors:
            raise RuntimeError(errors[-1])
        raise RuntimeError("Compression failed")

    if output_path.exists():
        output_path.unlink(missing_ok=True)
    best_path.replace(output_path)

    met_target = bool(target_bytes and best_size <= target_bytes)
    return {
        "output": output_path,
        "met_target": met_target,
        "target_bytes": target_bytes,
        "best_size": best_size,
        "pass_index": best_idx,
        "pass_count": total,
    }


def add_task(input_path, media="video"):
    global task_counter

    p = Path(input_path)
    if not p.exists():
        set_global_status(f"Missing file: {p.name}", "#ff8080")
        return
    if media == "video" and p.suffix.lower() != ".mp4":
        set_global_status(f"Skipped (not mp4): {p.name}", "#ff8080")
        return

    settings = None
    if media == "image":
        if not PIL_AVAILABLE:
            set_global_status("Install Pillow: py -m pip install Pillow", "#ff8080")
            return
        from image_compression import IMAGE_EXTENSIONS
        if p.suffix.lower() not in IMAGE_EXTENSIONS or not p.is_file():
            set_global_status(f"Unsupported image: {p.name}", "#ff8080")
            return
        try:
            target = float(image_target_var.get().replace(",", ".")) if image_brutal_var.get() else 0
            import math
            if not math.isfinite(target) or target < 0 or (image_brutal_var.get() and int(target * 1048576) < 1):
                raise ValueError
        except ValueError:
            set_global_status("Enter a positive target size in MB.", "#ff8080")
            return
        settings = (image_preset_var.get(), int(target * 1048576), image_format_var.get(), output_dir_var.get().strip(), image_keep_name_var.get())

    task_counter += 1
    tid = task_counter

    row = ttk.Frame(image_tasks_container if media == "image" else tasks_container, padding=(8, 6))
    row.pack(fill="x", padx=8, pady=4)

    name_lbl = ttk.Label(row, text=p.name)
    name_lbl.grid(row=0, column=0, sticky="w")

    status_lbl = ttk.Label(row, text="Queued", foreground="#aaaaaa")
    status_lbl.grid(row=0, column=1, sticky="e", padx=(8, 0))

    bar = ttk.Progressbar(row, maximum=100, value=0, length=320)
    bar.grid(row=1, column=0, columnspan=2, sticky="we", pady=(6, 4))

    btn_frame = ttk.Frame(row)
    btn_frame.grid(row=2, column=0, columnspan=2, sticky="e")

    download_btn = ttk.Button(btn_frame, text="Download", state="disabled",
                              command=lambda _tid=tid: download_one(_tid))
    download_btn.pack(side="right", padx=(4, 0))

    open_btn = ttk.Button(btn_frame, text="Open", state="disabled",
                          command=lambda _tid=tid: open_output_file(_tid))
    open_btn.pack(side="right")

    row.columnconfigure(0, weight=1)

    tasks[tid] = {
        "media": media,
        "settings": settings,
        "input": p,
        "output": None,
        "row": row,
        "status": status_lbl,
        "bar": bar,
        "download_btn": download_btn,
        "open_btn": open_btn,
        "done": False,
        "error": None,
    }

    if media == "image":
        threading.Thread(target=image_worker, args=(tid,), daemon=True).start()
    else:
        start_compression(tid)


def choose_images():
    selected = filedialog.askopenfilenames(title="Select images", filetypes=[
        ("Images", "*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.gif")])
    for path in selected:
        add_task(path, "image")


def on_image_drop(event):
    for path in normalize_dropped_paths(event.data):
        add_task(path, "image")


def image_worker(tid):
    task = tasks[tid]
    try:
        from image_compression import compress_image
        preset, target, fmt, folder, keep_name = task["settings"]
        source = task["input"]
        suffix = source.suffix.lower() if fmt == "Keep original" else {"JPEG": ".jpg", "PNG": ".png", "WebP": ".webp"}[fmt]
        if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
            suffix = ".png"
        directory = Path(folder) if folder else Path.home() / "Desktop"
        directory.mkdir(parents=True, exist_ok=True)
        log_queue_event("Image Compressor", source.name, "Started", preset)
        ui_queue.put(("start", tid, "Compressing"))
        index = 0
        while True:
            ending = f"_{index}" if index else ""
            stem = source.stem if keep_name else f"{source.stem}_compressed"
            output = directory / f"{stem}{ending}{suffix}"
            try:
                result = compress_image(source, output, preset, target,
                    progress_callback=lambda pct: ui_queue.put(("progress", tid, pct)),
                    status_callback=lambda msg: ui_queue.put(("status", tid, msg)))
                break
            except FileExistsError:
                index += 1
        note = f"Image: {format_bytes_human(source.stat().st_size)} -> {format_bytes_human(result['best_size'])}"
        if target:
            note += " | Target reached" if result["met_target"] else " | Best effort: target not reached"
        log_queue_event("Image Compressor", source.name, "Done", note)
        ui_queue.put(("done", tid, str(output), note))
    except Exception as ex:
        log_queue_event("Image Compressor", task["input"].name, "Failed", str(ex))
        ui_queue.put(("error", tid, str(ex)))


def start_compression(tid):
    t = threading.Thread(target=compress_worker, args=(tid,), daemon=True)
    t.start()


def compress_worker(tid):
    task = tasks.get(tid)
    if not task:
        return

    target_bytes, target_error = get_compression_target_bytes()
    if target_error:
        ui_queue.put(("error", tid, target_error))
        return

    mode_label = "Brutal target" if target_bytes else "Preset"
    log_queue_event("Compressor", task["input"].name, "Started", mode_label)

    ffmpeg_executable = resolve_ffmpeg()
    if not ffmpeg_executable:
        ui_queue.put(("error", tid, "Set ffmpeg.exe first."))
        return

    out_dir = Path(output_dir_var.get().strip()) if output_dir_var.get().strip() else (Path.home() / "Desktop")
    out_dir.mkdir(parents=True, exist_ok=True)

    output_path = unique_output_path(out_dir, task["input"].stem)

    try:
        ui_queue.put(("start", tid, "Compressing"))
        result = compress_with_strategy(
            task["input"],
            output_path,
            progress_callback=lambda pct: ui_queue.put(("progress", tid, pct)),
            status_callback=lambda msg: ui_queue.put(("status", tid, msg)),
        )

        note = ""
        if result["target_bytes"]:
            target_label = format_bytes_human(result["target_bytes"])
            best_label = format_bytes_human(result["best_size"])
            if result["met_target"]:
                note = f"Target reached: {best_label} (<= {target_label})"
            else:
                note = f"Best effort: {best_label} (target {target_label} not reached)"

        log_queue_event("Compressor", task["input"].name, "Done", str(output_path))
        ui_queue.put(("done", tid, str(output_path), note))
    except FileNotFoundError:
        log_queue_event("Compressor", task["input"].name, "Failed", "ffmpeg.exe not found")
        ui_queue.put(("error", tid, "ffmpeg.exe not found"))
    except Exception as ex:
        log_queue_event("Compressor", task["input"].name, "Failed", str(ex))
        ui_queue.put(("error", tid, str(ex)))


def process_ui_queue():
    global yt_download_running, channel_fetch_running, channel_playlists, channel_videos, channel_batch_running

    try:
        while True:
            item = ui_queue.get_nowait()
            event = item[0]

            if event == "yt_progress":
                yt_progress["value"] = float(item[1])
                continue
            if event == "yt_status":
                yt_status_var.set(item[1])
                continue
            if event == "yt_done":
                yt_download_running = False
                yt_download_btn.config(state="normal")
                yt_status_var.set("Done")
                set_global_status(item[1], "#7CFC00")
                continue
            if event == "yt_error":
                yt_download_running = False
                yt_download_btn.config(state="normal")
                yt_status_var.set("Failed")
                yt_progress["value"] = 0
                set_global_status(f"YouTube error: {item[1]}", "#ff8080")
                continue

            if event == "pdf_progress":
                pdf_progress["value"] = float(item[1])
                continue
            if event == "pdf_done":
                result = item[1]
                pdf_compress_btn.config(state="normal")
                pdf_progress["value"] = 100
                output_path = result["output"]
                target_label = format_bytes_human(result["target_bytes"])
                result_label = format_bytes_human(result["best_size"])
                if result["met_target"]:
                    pdf_status_var.set(f"Done: {result_label} (target <= {target_label})")
                    set_global_status(f"PDF compressed: {output_path.name}", "#7CFC00")
                else:
                    pdf_status_var.set(f"Best effort: {result_label}; target {target_label} not reached")
                    set_global_status("PDF compressed, but target size was not reached.", "#ffcc66")
                continue
            if event == "pdf_error":
                pdf_compress_btn.config(state="normal")
                pdf_progress["value"] = 0
                pdf_status_var.set(f"Failed: {item[1]}")
                set_global_status(f"PDF error: {item[1]}", "#ff8080")
                continue

            if event == "ch_status":
                channel_status_var.set(item[1])
                continue
            if event == "ch_playlists_loaded":
                channel_fetch_running = False
                channel_load_btn.config(state="normal")
                channel_playlists = item[1]
                channel_playlist_listbox.delete(0, tk.END)
                clear_channel_video_rows()
                channel_videos = []

                for pl in channel_playlists:
                    channel_playlist_listbox.insert(tk.END, pl["title"])

                if channel_playlists:
                    channel_playlist_listbox.selection_clear(0, tk.END)
                    channel_playlist_listbox.selection_set(0)
                    channel_playlist_listbox.activate(0)
                    channel_playlist_listbox.see(0)
                    channel_status_var.set(f"Loaded {len(channel_playlists)} playlist(s). Opening first playlist...")
                    set_global_status("Channel playlists loaded.", "#7CFC00")
                    start_channel_load_videos_for_selected()
                else:
                    channel_status_var.set("No public playlists found.")
                    set_global_status("No public playlists found.", "#ffcc66")
                continue
            if event == "ch_videos_loaded":
                playlist_title = item[1]
                channel_videos = item[2]
                populate_channel_video_rows(channel_videos)
                channel_status_var.set(f"{playlist_title}: {len(channel_videos)} video(s)")
                set_global_status("Playlist loaded.", "#7CFC00")
                continue
            if event == "ch_thumb_loaded":
                video_index = item[1]
                raw = item[2]
                lbl = channel_thumb_labels.get(video_index)
                if lbl and PIL_AVAILABLE:
                    try:
                        img = Image.open(io.BytesIO(raw)).convert("RGB")
                        resample = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
                        img = ImageOps.fit(img, CHANNEL_THUMBNAIL_SIZE, method=resample)
                        photo = ImageTk.PhotoImage(img)
                        lbl.config(image=photo, text="")
                        channel_thumb_images[video_index] = photo
                    except Exception:
                        pass
                continue
            if event == "ch_item_done":
                channel_status_var.set(item[1])
                set_global_status(item[1], "#7CFC00")
                continue
            if event == "ch_batch_done":
                channel_batch_running = False
                channel_bulk_mode_combo.config(state="readonly")
                channel_bulk_run_btn.config(state="normal")
                ok_count, fail_count = item[1], item[2]
                channel_status_var.set(f"Whole playlist finished. OK: {ok_count}, Failed: {fail_count}")
                set_global_status(f"Whole playlist finished. OK: {ok_count}, Failed: {fail_count}", "#7CFC00")
                continue
            if event == "ch_error":
                if channel_fetch_running:
                    channel_fetch_running = False
                    channel_load_btn.config(state="normal")
                channel_status_var.set("Failed")
                set_global_status(f"Channel error: {item[1]}", "#ff8080")
                continue
            if event == "health_result":
                health_tree.delete(*health_tree.get_children())
                ok_count = 0
                for name, ok, details in item[1]:
                    status = "OK" if ok else "Issue"
                    color = "#7CFC00" if ok else "#ff8080"
                    health_tree.insert("", "end", values=(name, status, details), tags=(status,))
                    if ok:
                        ok_count += 1

                health_tree.tag_configure("OK", foreground="#9AE6B4")
                health_tree.tag_configure("Issue", foreground="#FCA5A5")
                health_run_btn.config(state="normal")
                health_status_var.set(f"Health check done: {ok_count}/{len(item[1])} OK")
                continue

            tid = item[1]
            task = tasks.get(tid)
            if not task:
                continue

            if event == "start":
                task["status"].config(text="Compressing...", foreground="#ffcc66")
            elif event == "status":
                msg = item[2]
                task["status"].config(text=msg, foreground="#ffcc66")
            elif event == "progress":
                pct = float(item[2])
                task["bar"]["value"] = pct
                task["status"].config(text=f"{pct:.0f}%")
            elif event == "done":
                out = item[2]
                note = item[3] if len(item) > 3 else ""
                task["output"] = out
                task["done"] = True
                task["bar"]["value"] = 100
                task["status"].config(text="Done", foreground="#7CFC00")
                task["download_btn"].config(state="normal")
                task["open_btn"].config(state="normal")
                if note:
                    set_global_status(note, "#ffcc66")
                else:
                    set_global_status("Finished one file.", "#7CFC00")
            elif event == "error":
                msg = item[2]
                task["error"] = msg
                task["status"].config(text="Failed", foreground="#ff8080")
                set_global_status(f"Error: {msg}", "#ff8080")
    except queue.Empty:
        pass

    root.after(120, process_ui_queue)


def choose_files():
    selected = filedialog.askopenfilenames(
        title="Select MP4 files",
        filetypes=[("MP4 Video", "*.mp4")]
    )
    for path in selected:
        add_task(path)


def clear_tasks():
    global task_counter
    for tid in [tid for tid, task in tasks.items() if task.get("media") != "image"]:
        del tasks[tid]
    for widget in tasks_container.winfo_children():
        widget.destroy()


def on_drop(event):
    clear_tasks()
    paths = normalize_dropped_paths(event.data)
    for p in paths:
        add_task(p)


def open_output_file(tid):
    task = tasks.get(tid)
    if not task or not task.get("output"):
        return
    output_path = Path(task["output"])
    if output_path.exists():
        subprocess.run(["explorer", str(output_path)], check=False)


def download_one(tid):
    task = tasks.get(tid)
    if not task or not task.get("output"):
        return
    src = Path(task["output"])
    if not src.exists():
        set_global_status("Output file missing.", "#ff8080")
        return
    try:
        subprocess.run(["explorer", "/select,", str(src)], check=False)
        set_global_status(f"Opened folder: {src.name}", "#7CFC00")
    except Exception as ex:
        set_global_status(f"Error: {ex}", "#ff8080")


def download_all():
    completed = [t for t in tasks.values() if t.get("done") and t.get("output")]
    if not completed:
        set_global_status("No finished files to download.", "#ff8080")
        return

    dest_dir = Path(output_dir_var.get().strip()) if output_dir_var.get().strip() else (Path.home() / "Desktop")
    try:
        subprocess.run(["explorer", str(dest_dir)], check=False)
        set_global_status(f"Opened output folder ({len(completed)} file(s)).", "#7CFC00")
    except Exception as ex:
        set_global_status(f"Error: {ex}", "#ff8080")


RESOLUTION_MAP = {
    "Best available": None,
    "2160p (4K)": 2160,
    "1440p": 1440,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
    "360p": 360,
    "Worst available": "worst",
}

CHANNEL_BULK_MODE_MAP = {
    "Video (MP4)": "video",
    "Video Compressed": "video_compressed",
    "MP3": "mp3",
    "MP3 Compressed": "mp3_compressed",
}

COMPRESS_PRESETS = {
    "Balanced": {"scale": 1280, "crf": 30, "preset": "medium", "audio_k": 96},
    "Quality": {"scale": 1920, "crf": 24, "preset": "slow", "audio_k": 128},
    "Small Size": {"scale": 960, "crf": 34, "preset": "medium", "audio_k": 72},
    "Fast": {"scale": 1280, "crf": 30, "preset": "veryfast", "audio_k": 96},
}


def log_queue_event(source, item, status, details=""):
    queue_event_log.append({
        "time": datetime.now().strftime("%H:%M:%S"),
        "source": source,
        "item": item,
        "status": status,
        "details": details,
    })
    if len(queue_event_log) > MAX_QUEUE_EVENTS:
        del queue_event_log[0:len(queue_event_log) - MAX_QUEUE_EVENTS]


def get_selected_compress_preset():
    selected = "Balanced"
    if "compress_preset_var" in globals():
        selected = compress_preset_var.get().strip() or "Balanced"
    selected = selected if selected in COMPRESS_PRESETS else "Balanced"
    return COMPRESS_PRESETS[selected]


def is_output_writable(path_value):
    out_dir = Path(path_value.strip()) if path_value.strip() else (Path.home() / "Desktop")
    out_dir.mkdir(parents=True, exist_ok=True)
    probe = out_dir / ".write_test.tmp"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True, str(out_dir)
    except Exception as ex:
        return False, f"{out_dir} ({ex})"


def start_health_check():
    health_run_btn.config(state="disabled")
    health_status_var.set("Running checks...")
    threading.Thread(target=health_check_worker, daemon=True).start()


def health_check_worker():
    checks = []

    ffmpeg_executable = resolve_ffmpeg()
    checks.append(("ffmpeg", bool(ffmpeg_executable), ffmpeg_executable or "Not found"))

    ffprobe_executable = resolve_ffprobe(ffmpeg_executable) if ffmpeg_executable else ""
    checks.append(("ffprobe", bool(ffprobe_executable), ffprobe_executable or "Not found"))

    checks.append(("yt-dlp", YTDLP_AVAILABLE, "Installed" if YTDLP_AVAILABLE else "Missing"))
    checks.append(("Pillow", PIL_AVAILABLE, "Installed" if PIL_AVAILABLE else "Missing"))
    checks.append(("PyMuPDF", PYMUPDF_AVAILABLE, "Installed" if PYMUPDF_AVAILABLE else "Missing"))

    ok_write, write_details = is_output_writable(output_dir_var.get())
    checks.append(("Output folder write", ok_write, write_details))

    net_ok = False
    net_msg = "Unavailable"
    try:
        req = urllib.request.Request("https://www.youtube.com", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8):
            net_ok = True
            net_msg = "Reachable"
    except Exception as ex:
        net_msg = str(ex)
    checks.append(("YouTube reachability", net_ok, net_msg))

    ui_queue.put(("health_result", checks))


def build_video_ydl_options(out_dir, cap, has_ffmpeg, ffmpeg_executable, progress_hook=None):
    opts = {
        "outtmpl": str(out_dir / "%(title).180B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "quiet": True,
    }
    if progress_hook:
        opts["progress_hooks"] = [progress_hook]

    if has_ffmpeg:
        if cap == "worst":
            opts["format"] = "worstvideo+worstaudio[ext=m4a]/worst[ext=mp4]/worst"
        elif isinstance(cap, int):
            opts["format"] = f"bestvideo[height<={cap}]+bestaudio[ext=m4a]/best[height<={cap}][ext=mp4]/best[height<={cap}]"
        else:
            opts["format"] = "bestvideo+bestaudio[ext=m4a]/best[ext=mp4]/best"

        opts["merge_output_format"] = "mp4"
        opts["ffmpeg_location"] = ffmpeg_executable
        opts["postprocessors"] = [{
            "key": "FFmpegVideoConvertor",
            "preferedformat": "mp4",
        }]
        opts["postprocessor_args"] = [
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-movflags", "+faststart",
        ]
    else:
        if cap == "worst":
            opts["format"] = "worst[acodec!=none]/worst"
        elif isinstance(cap, int):
            opts["format"] = f"best[height<={cap}][acodec!=none]/best[height<={cap}]/best"
        else:
            opts["format"] = "best[acodec!=none]/best"

    return opts


def find_downloaded_path(info):
    if not info:
        return None

    requested = info.get("requested_downloads") or []
    for item in requested:
        p = item.get("filepath") or item.get("_filename")
        if p:
            path_obj = Path(p)
            if path_obj.exists():
                return path_obj

    direct = info.get("filepath") or info.get("_filename")
    if direct:
        path_obj = Path(direct)
        if path_obj.exists():
            return path_obj

    return None


def compress_existing_video(input_path):
    src = Path(input_path)
    if not src.exists():
        raise RuntimeError("Downloaded file is missing.")

    out_dir = Path(output_dir_var.get().strip()) if output_dir_var.get().strip() else (Path.home() / "Desktop")
    out_dir.mkdir(parents=True, exist_ok=True)

    output_path = unique_output_path(out_dir, src.stem)
    result = compress_with_strategy(
        src,
        output_path,
        progress_callback=lambda pct: ui_queue.put(("ch_status", f"Compressing... {pct:.0f}%")),
        status_callback=lambda msg: ui_queue.put(("ch_status", msg)),
    )
    if result["target_bytes"]:
        target_label = format_bytes_human(result["target_bytes"])
        best_label = format_bytes_human(result["best_size"])
        if result["met_target"]:
            ui_queue.put(("ch_status", f"Target reached: {best_label} (<= {target_label})"))
        else:
            ui_queue.put(("ch_status", f"Best effort: {best_label} (target {target_label} not reached)"))
    return result["output"]


def normalize_channel_playlists_url(url):
    raw = (url or "").strip()
    if not raw:
        return raw
    if "youtube.com/@" in raw and "/playlists" not in raw:
        return raw.rstrip("/") + "/playlists"
    return raw


def choose_thumbnail_url(entry, video_url, video_id):
    thumbs = entry.get("thumbnails") or []
    if thumbs:
        # Prefer the biggest thumbnail in the list for better clarity.
        best = max(thumbs, key=lambda t: (t.get("width") or 0, t.get("height") or 0))
        best_url = best.get("url") or ""
        if best_url:
            return best_url

    single = entry.get("thumbnail") or ""
    if single:
        return single

    vid = video_id or ""
    if not vid and video_url:
        parsed = urllib.parse.urlparse(video_url)
        query = urllib.parse.parse_qs(parsed.query)
        vid = (query.get("v") or [""])[0]

    if vid:
        return f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"

    return ""


def fetch_thumbnail_bytes(url):
    if not url:
        return None
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as response:
        return response.read()


def thumbnail_worker(video_index, video_id, thumb_url):
    candidates = []
    if video_id:
        candidates.extend([
            f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg",
            f"https://i.ytimg.com/vi/{video_id}/sddefault.jpg",
            f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
            f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
        ])
    if thumb_url:
        candidates.append(thumb_url)

    try:
        for candidate in candidates:
            try:
                data = fetch_thumbnail_bytes(candidate)
                if data and len(data) > 1024:
                    ui_queue.put(("ch_thumb_loaded", video_index, data))
                    return
            except Exception:
                continue
    except Exception:
        pass


def run_channel_video_download(video_url, video_title, compressed):
    out_dir = Path(output_dir_var.get().strip()) if output_dir_var.get().strip() else (Path.home() / "Desktop")
    out_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg_executable = resolve_ffmpeg()
    has_ffmpeg = bool(ffmpeg_executable)
    cap = RESOLUTION_MAP.get(channel_resolution_var.get().strip() or "Best available")

    opts = build_video_ydl_options(out_dir, cap, has_ffmpeg, ffmpeg_executable)
    opts["noplaylist"] = True

    log_queue_event("Channel", video_title, "Started", "Compressed" if compressed else "Download")
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(video_url, download=True)

    downloaded = find_downloaded_path(info)
    if compressed:
        if not downloaded:
            raise RuntimeError("Could not find downloaded file to compress.")
        compressed_path = compress_existing_video(downloaded)
        try:
            downloaded.unlink(missing_ok=True)
        except Exception:
            pass
        log_queue_event("Channel", video_title, "Done", str(compressed_path))
        return f"Compressed done: {video_title}", str(compressed_path)

    final_path = str(downloaded) if downloaded else str(out_dir)
    log_queue_event("Channel", video_title, "Done", final_path)
    return f"Download done: {video_title}", final_path


def run_channel_audio_download(video_url, video_title, compressed):
    out_dir = Path(output_dir_var.get().strip()) if output_dir_var.get().strip() else (Path.home() / "Desktop")
    out_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg_executable = resolve_ffmpeg()
    if not ffmpeg_executable:
        raise RuntimeError("MP3 conversion requires ffmpeg.exe. Click 'Set FFmpeg EXE'.")

    quality = "96" if compressed else "192"
    opts = {
        "outtmpl": str(out_dir / "%(title).180B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "format": "bestaudio/best",
        "ffmpeg_location": ffmpeg_executable,
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": quality,
        }],
    }

    log_queue_event("Channel", video_title, "Started", "MP3 compressed" if compressed else "MP3")
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(video_url, download=True)

    downloaded = find_downloaded_path(info)
    label = "MP3 compressed done" if compressed else "MP3 done"
    final_path = str(downloaded) if downloaded else str(out_dir)
    log_queue_event("Channel", video_title, "Done", final_path)
    return f"{label}: {video_title}", final_path


def run_channel_download_by_mode(video_url, video_title, mode):
    if mode == "video":
        return run_channel_video_download(video_url, video_title, compressed=False)
    if mode == "video_compressed":
        return run_channel_video_download(video_url, video_title, compressed=True)
    if mode == "mp3":
        return run_channel_audio_download(video_url, video_title, compressed=False)
    if mode == "mp3_compressed":
        return run_channel_audio_download(video_url, video_title, compressed=True)
    raise RuntimeError(f"Unknown mode: {mode}")


def start_channel_fetch_playlists():
    global channel_fetch_running

    if channel_fetch_running:
        set_global_status("Channel query already running.", "#ffcc66")
        return

    if not YTDLP_AVAILABLE:
        set_global_status("Missing dependency: pip install yt-dlp", "#ff8080")
        return

    url = channel_url_var.get().strip()
    if not url:
        set_global_status("Paste a channel URL first.", "#ff8080")
        return

    channel_fetch_running = True
    channel_load_btn.config(state="disabled")
    channel_status_var.set("Loading playlists...")
    thread = threading.Thread(target=channel_fetch_playlists_worker, args=(url,), daemon=True)
    thread.start()


def channel_fetch_playlists_worker(channel_url):
    url = normalize_channel_playlists_url(channel_url)
    try:
        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            "extract_flat": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

        entries = info.get("entries") or []
        playlists = []
        seen = set()
        for entry in entries:
            pid = entry.get("id", "")
            title = entry.get("title") or pid or "Untitled playlist"
            purl = entry.get("url") or ""

            if purl.startswith("/"):
                purl = "https://www.youtube.com" + purl
            if purl and "playlist?list=" in purl:
                pass
            elif pid.startswith("PL"):
                purl = f"https://www.youtube.com/playlist?list={pid}"
            else:
                continue

            if purl in seen:
                continue
            seen.add(purl)
            playlists.append({"title": title, "url": purl})

        ui_queue.put(("ch_playlists_loaded", playlists))
    except Exception as ex:
        ui_queue.put(("ch_error", str(ex)))


def start_channel_load_videos_for_selected(event=None):
    _ = event
    if not channel_playlists:
        return

    selected = channel_playlist_listbox.curselection()
    if not selected:
        return

    idx = selected[0]
    if idx < 0 or idx >= len(channel_playlists):
        return

    playlist = channel_playlists[idx]
    channel_status_var.set(f"Loading playlist: {playlist['title']}")
    t = threading.Thread(target=channel_fetch_playlist_videos_worker, args=(playlist,), daemon=True)
    t.start()


def channel_fetch_playlist_videos_worker(playlist):
    try:
        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            "extract_flat": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(playlist["url"], download=False)

        entries = info.get("entries") or []
        videos = []
        for entry in entries:
            vid = entry.get("id", "")
            title = entry.get("title") or vid or "Untitled video"
            vurl = entry.get("url") or ""

            if vurl.startswith("/"):
                vurl = "https://www.youtube.com" + vurl
            if not vurl.startswith("http") and vid:
                vurl = f"https://www.youtube.com/watch?v={vid}"
            if not vurl:
                continue

            thumb = choose_thumbnail_url(entry, vurl, vid)

            videos.append({"id": vid, "title": title, "url": vurl, "thumbnail": thumb})

        ui_queue.put(("ch_videos_loaded", playlist["title"], videos))
    except Exception as ex:
        ui_queue.put(("ch_error", str(ex)))


def start_channel_video_download(video_url, video_title, compressed=False):
    if not YTDLP_AVAILABLE:
        set_global_status("Missing dependency: pip install yt-dlp", "#ff8080")
        return

    mode = "compressed" if compressed else "normal"
    channel_status_var.set(f"Downloading: {video_title} ({mode})")
    t = threading.Thread(
        target=channel_video_download_worker,
        args=(video_url, video_title, compressed),
        daemon=True,
    )
    t.start()


def start_channel_whole_playlist_download(mode="video"):
    global channel_batch_running

    if channel_batch_running:
        set_global_status("Whole playlist download already running.", "#ffcc66")
        return

    if not channel_videos:
        set_global_status("Load a playlist first.", "#ff8080")
        return

    channel_status_var.set(f"Starting whole playlist ({mode})...")
    channel_batch_running = True
    channel_bulk_mode_combo.config(state="disabled")
    channel_bulk_run_btn.config(state="disabled")

    videos_copy = list(channel_videos)
    t = threading.Thread(
        target=channel_whole_playlist_download_worker,
        args=(videos_copy, mode),
        daemon=True,
    )
    t.start()


def start_channel_bulk_action():
    selected = channel_bulk_mode_var.get().strip()
    mode = CHANNEL_BULK_MODE_MAP.get(selected, "video")
    start_channel_whole_playlist_download(mode=mode)


def channel_whole_playlist_download_worker(videos, mode):
    ok_count = 0
    fail_count = 0

    try:
        for index, video in enumerate(videos, start=1):
            title = video.get("title", "Untitled video")
            url = video.get("url", "")
            if not url:
                fail_count += 1
                continue

            ui_queue.put(("ch_status", f"{index}/{len(videos)}: {title} ({mode})"))
            try:
                msg, path = run_channel_download_by_mode(url, title, mode)
                ui_queue.put(("ch_item_done", msg, path))
                ok_count += 1
            except Exception as ex:
                ui_queue.put(("ch_error", f"{title}: {ex}"))
                fail_count += 1
    finally:
        ui_queue.put(("ch_batch_done", ok_count, fail_count))


def channel_video_download_worker(video_url, video_title, compressed):
    try:
        msg, path = run_channel_video_download(video_url, video_title, compressed)
        ui_queue.put(("ch_item_done", msg, path))
    except Exception as ex:
        log_queue_event("Channel", video_title, "Failed", str(ex))
        ui_queue.put(("ch_error", str(ex)))


def start_youtube_download():
    global yt_download_running

    if yt_download_running:
        set_global_status("A YouTube download is already running.", "#ffcc66")
        return

    url = yt_url_var.get().strip()
    if not url:
        set_global_status("Paste a YouTube URL first.", "#ff8080")
        return

    media_mode = yt_media_var.get().strip() or "Video"
    resolution_label = yt_resolution_var.get().strip() or "Best available"

    yt_download_running = True
    yt_download_btn.config(state="disabled")
    yt_progress["value"] = 0
    yt_status_var.set("Starting download...")
    log_queue_event("YouTube", url, "Started", f"{media_mode} @ {resolution_label}")
    set_global_status("YouTube download started.", "#7CFC00")

    worker = threading.Thread(
        target=youtube_download_worker,
        args=(url, media_mode, resolution_label),
        daemon=True,
    )
    worker.start()


def youtube_download_worker(url, media_mode, resolution_label):
    if not YTDLP_AVAILABLE:
        ui_queue.put(("yt_error", "Missing dependency: pip install yt-dlp"))
        return

    out_dir = Path(output_dir_var.get().strip()) if output_dir_var.get().strip() else (Path.home() / "Desktop")
    out_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg_executable = resolve_ffmpeg()
    has_ffmpeg = bool(ffmpeg_executable)
    cap = RESOLUTION_MAP.get(resolution_label)

    def progress_hook(data):
        status = data.get("status")
        if status == "downloading":
            downloaded = data.get("downloaded_bytes", 0)
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            if total:
                pct = max(0.0, min(100.0, (downloaded / total) * 100.0))
                ui_queue.put(("yt_progress", pct))
                ui_queue.put(("yt_status", f"Downloading... {pct:.0f}%"))
            else:
                ui_queue.put(("yt_status", "Downloading..."))
        elif status == "finished":
            ui_queue.put(("yt_progress", 100.0))
            ui_queue.put(("yt_status", "Finalizing file..."))

    ydl_opts = {
        "outtmpl": str(out_dir / "%(title).180B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "progress_hooks": [progress_hook],
    }

    if media_mode == "Audio":
        ydl_opts["format"] = "bestaudio/best"
        if has_ffmpeg:
            ydl_opts["ffmpeg_location"] = ffmpeg_executable
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }]
    else:
        if has_ffmpeg:
            if cap == "worst":
                ydl_opts["format"] = "worstvideo+worstaudio[ext=m4a]/worst[ext=mp4]/worst"
            elif isinstance(cap, int):
                ydl_opts["format"] = f"bestvideo[height<={cap}]+bestaudio[ext=m4a]/best[height<={cap}][ext=mp4]/best[height<={cap}]"
            else:
                ydl_opts["format"] = "bestvideo+bestaudio[ext=m4a]/best[ext=mp4]/best"
            ydl_opts["merge_output_format"] = "mp4"
            ydl_opts["ffmpeg_location"] = ffmpeg_executable
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegVideoConvertor",
                "preferedformat": "mp4",
            }]
            ydl_opts["postprocessor_args"] = [
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-movflags", "+faststart",
            ]
        else:
            if cap == "worst":
                ydl_opts["format"] = "worst[acodec!=none]/worst"
            elif isinstance(cap, int):
                ydl_opts["format"] = f"best[height<={cap}][acodec!=none]/best[height<={cap}]/best"
            else:
                ydl_opts["format"] = "best[acodec!=none]/best"

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
        log_queue_event("YouTube", url, "Done", str(out_dir))
        ui_queue.put(("yt_done", f"Saved to: {out_dir}"))
    except Exception as ex:
        log_queue_event("YouTube", url, "Failed", str(ex))
        ui_queue.put(("yt_error", str(ex)))


def apply_presets():
    selected_compress = compress_preset_var.get().strip()
    selected_yt_mode = preset_yt_mode_var.get().strip()
    selected_yt_res = preset_yt_res_var.get().strip()

    if selected_compress in COMPRESS_PRESETS:
        set_config_value("compress_preset", selected_compress)
    if selected_yt_mode in ("Video", "Audio"):
        set_config_value("yt_default_mode", selected_yt_mode)
        yt_media_var.set(selected_yt_mode)
    if selected_yt_res in RESOLUTION_MAP:
        set_config_value("yt_default_resolution", selected_yt_res)
        yt_resolution_var.set(selected_yt_res)
        channel_resolution_var.set(selected_yt_res)

    set_config_value("extreme_target_enabled", bool(extreme_mode_var.get()))
    set_config_value("target_size_mb", target_size_mb_var.get().strip())

    set_global_status("Presets saved.", "#7CFC00")


def clear_queue_events():
    queue_event_log.clear()
    refresh_queue_manager_view()


def refresh_queue_manager_view():
    if "queue_tree" not in globals():
        return

    queue_tree.delete(*queue_tree.get_children())
    recent = queue_event_log[-300:]
    for event in recent:
        queue_tree.insert(
            "",
            "end",
            values=(event["time"], event["source"], event["item"], event["status"], event["details"]),
        )

    queue_summary_var.set(f"Events: {len(queue_event_log)}")
    root.after(800, refresh_queue_manager_view)


# ---------------- UI ----------------
BG_MAIN = "#121722"
BG_SURFACE = "#1A2233"
BG_PANEL = "#222C40"
BG_INPUT = "#1B2538"
FG_MAIN = "#EAF1FF"
FG_MUTED = "#9FB0CF"
ACCENT = "#3DA9FC"
ACCENT_HOVER = "#58B6FF"
ACCENT_DARK = "#2D8FDE"

root = TkinterDnD.Tk() if DND_AVAILABLE else tk.Tk()
root.title("ALL IN ONE TOOlBOX")
root.geometry("860x620")
root.configure(bg=BG_MAIN)

style = ttk.Style()
style.theme_use("clam")
style.configure(".", background=BG_MAIN, foreground=FG_MAIN, fieldbackground=BG_INPUT)
style.configure("TFrame", background=BG_MAIN)
style.configure("TLabel", background=BG_MAIN, foreground=FG_MAIN)
style.configure("Muted.TLabel", background=BG_MAIN, foreground=FG_MUTED)

style.configure("TButton", padding=7, background=BG_PANEL, foreground=FG_MAIN, bordercolor="#425271")
style.map("TButton",
        background=[("active", "#2A3852"), ("pressed", "#1F2C44"), ("disabled", "#1F2635")],
        foreground=[("disabled", "#7E8CA6")])

style.configure("Accent.TButton", padding=7, background=ACCENT, foreground="#FFFFFF", bordercolor=ACCENT_DARK)
style.map("Accent.TButton",
        background=[("active", ACCENT_HOVER), ("pressed", ACCENT_DARK), ("disabled", "#2B4A63")],
        foreground=[("disabled", "#D0E8FF")])

style.configure("TEntry", fieldbackground=BG_INPUT, foreground=FG_MAIN, insertcolor=FG_MAIN)

style.configure("TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_INPUT,
            foreground=FG_MAIN,
            arrowcolor=FG_MAIN,
            bordercolor="#516389")
style.map("TCombobox",
        fieldbackground=[("readonly", BG_INPUT), ("disabled", "#2A3348")],
        foreground=[("readonly", FG_MAIN), ("disabled", "#7E8CA6")],
        selectbackground=[("readonly", ACCENT_DARK)],
          selectforeground=[("readonly", "#ffffff")])

style.configure("Horizontal.TProgressbar", troughcolor="#25314A", background=ACCENT, bordercolor="#25314A")
style.configure("TNotebook", background=BG_MAIN, borderwidth=0)
style.configure("TNotebook.Tab", padding=(12, 7), background=BG_PANEL, foreground=FG_MAIN)
style.map("TNotebook.Tab",
        background=[("selected", ACCENT_DARK), ("active", "#366A9D")],
          foreground=[("selected", "#ffffff"), ("active", "#ffffff")])


def bind_mousewheel_to_canvas(canvas_widget, active_area_widget):
    def _on_mousewheel(event):
        if event.delta:
            canvas_widget.yview_scroll(int(-event.delta / 120), "units")
        return "break"

    def _on_linux_up(_):
        canvas_widget.yview_scroll(-1, "units")
        return "break"

    def _on_linux_down(_):
        canvas_widget.yview_scroll(1, "units")
        return "break"

    def _bind(_):
        canvas_widget.bind_all("<MouseWheel>", _on_mousewheel)
        canvas_widget.bind_all("<Button-4>", _on_linux_up)
        canvas_widget.bind_all("<Button-5>", _on_linux_down)

    def _unbind(_):
        canvas_widget.unbind_all("<MouseWheel>")
        canvas_widget.unbind_all("<Button-4>")
        canvas_widget.unbind_all("<Button-5>")

    active_area_widget.bind("<Enter>", _bind)
    active_area_widget.bind("<Leave>", _unbind)

title = ttk.Label(root, text="THE TOOLBOX", font=("Segoe UI", 16, "bold"))
title.pack(pady=(14, 8))

top = ttk.Frame(root)
top.pack(fill="x", padx=12)

ttk.Button(top, text="Set FFmpeg EXE", command=choose_ffmpeg, style="Accent.TButton").pack(side="left", padx=(0, 6))
ttk.Button(top, text="Output folder", command=choose_output_folder).pack(side="left", padx=(0, 6))

output_default = get_config_value("output_dir", str(Path.home() / "Desktop"))
output_dir_var = tk.StringVar(value=output_default)
output_lbl = ttk.Label(root, text=f"Output: {output_dir_var.get()}")
output_lbl.pack(fill="x", padx=12, pady=(6, 8))
extreme_mode_var = tk.BooleanVar(value=bool(get_config_value("extreme_target_enabled", False)))
target_size_mb_var = tk.StringVar(value=str(get_config_value("target_size_mb", "8")))

def refresh_output_label(*_):
    output_lbl.config(text=f"Output: {output_dir_var.get()}")

output_dir_var.trace_add("write", refresh_output_label)

notebook = ttk.Notebook(root)
notebook.pack(fill="both", expand=True, padx=10, pady=(2, 8))

compressor_tab = ttk.Frame(notebook)
youtube_tab = ttk.Frame(notebook)
channel_tab = ttk.Frame(notebook)
queue_tab = ttk.Frame(notebook)
presets_tab = ttk.Frame(notebook)
health_tab = ttk.Frame(notebook)
pdf_tab = ttk.Frame(notebook)
notebook.add(compressor_tab, text="MP4 Compressor")
image_tab = ttk.Frame(notebook)
notebook.add(image_tab, text="Image Compressor")
notebook.add(pdf_tab, text="PDF Compressor")
pdf_organizer_tab = PDFOrganizer(notebook, lambda: output_dir_var.get(), DND_FILES if DND_AVAILABLE else None)
notebook.add(pdf_organizer_tab, text="PDF Organizer")
notebook.add(youtube_tab, text="YouTube Downloader")
notebook.add(channel_tab, text="Channel Playlists")
notebook.add(queue_tab, text="Queue Manager")
notebook.add(presets_tab, text="Presets")
notebook.add(health_tab, text="Health Check")

compressor_top = ttk.Frame(compressor_tab)
compressor_top.pack(fill="x", padx=12, pady=(8, 4))
ttk.Button(compressor_top, text="Add MP4 files", command=choose_files).pack(side="left", padx=(0, 6))
ttk.Button(compressor_top, text="Download All", command=download_all).pack(side="left")

compressor_target_row = ttk.Frame(compressor_tab)
compressor_target_row.pack(fill="x", padx=12, pady=(0, 6))

ttk.Checkbutton(
    compressor_target_row,
    text="Brutal target mode",
    variable=extreme_mode_var,
).pack(side="left")

ttk.Label(compressor_target_row, text="Target size (MB):").pack(side="left", padx=(12, 6))
ttk.Entry(compressor_target_row, textvariable=target_size_mb_var, width=8).pack(side="left")
ttk.Label(compressor_target_row, text="Example: 2.5", style="Muted.TLabel").pack(side="left", padx=(8, 0))

drop = tk.Label(
    compressor_tab,
    text="DROP ONE OR MORE MP4 FILES HERE",
    font=("Segoe UI", 11, "bold"),
    fg="#bdbdbd",
    bg="#2b2b2b",
    width=64,
    height=3,
    relief="ridge",
    bd=2
)
drop.pack(padx=12, pady=(2, 8), fill="x")

if DND_AVAILABLE:
    drop.drop_target_register(DND_FILES)
    drop.dnd_bind("<<Drop>>", on_drop)
else:
    drop.config(text="Drag & drop unavailable (install tkinterdnd2)")

list_wrap = ttk.Frame(compressor_tab)
list_wrap.pack(fill="both", expand=True, padx=10, pady=6)

canvas = tk.Canvas(list_wrap, bg="#1e1e1e", highlightthickness=0)
scroll = ttk.Scrollbar(list_wrap, orient="vertical", command=canvas.yview)
canvas.configure(yscrollcommand=scroll.set)

scroll.pack(side="right", fill="y")
canvas.pack(side="left", fill="both", expand=True)

tasks_container = ttk.Frame(canvas)
canvas_window = canvas.create_window((0, 0), window=tasks_container, anchor="nw")

def on_container_configure(_):
    canvas.configure(scrollregion=canvas.bbox("all"))

def on_canvas_configure(event):
    canvas.itemconfig(canvas_window, width=event.width)

tasks_container.bind("<Configure>", on_container_configure)
canvas.bind("<Configure>", on_canvas_configure)

# ---------------- Image Compressor Tab ----------------
image_preset_var = tk.StringVar(value="Balanced")
image_format_var = tk.StringVar(value="Keep original")
image_brutal_var = tk.BooleanVar(value=False)
image_keep_name_var = tk.BooleanVar(value=False)
image_target_var = tk.StringVar(value="1")
image_top = ttk.Frame(image_tab, padding=12)
image_top.pack(fill="x")
ttk.Button(image_top, text="Add image files", command=choose_images).pack(side="left", padx=(0, 6))
ttk.Button(image_top, text="Download All", command=download_all).pack(side="left")
ttk.Label(image_top, text="Preset").pack(side="left", padx=(12, 4))
ttk.Combobox(image_top, textvariable=image_preset_var, values=["Quality", "Balanced", "Small Size", "Fast"], state="readonly", width=12).pack(side="left")
ttk.Label(image_top, text="Output").pack(side="left", padx=(12, 4))
ttk.Combobox(image_top, textvariable=image_format_var, values=["Keep original", "JPEG", "PNG", "WebP"], state="readonly", width=13).pack(side="left")
image_target_row = ttk.Frame(image_tab, padding=(12, 0))
image_target_row.pack(fill="x")
ttk.Checkbutton(image_target_row, text="Brutal target mode", variable=image_brutal_var).pack(side="left")
ttk.Label(image_target_row, text="Target size (MB):").pack(side="left", padx=(12, 6))
ttk.Entry(image_target_row, textvariable=image_target_var, width=8).pack(side="left")
ttk.Checkbutton(image_target_row, text="Keep original filename", variable=image_keep_name_var).pack(side="left", padx=(16, 0))
ttk.Label(image_tab, text="JPG, PNG, WebP, BMP, TIFF, GIF (single frame). BMP/TIFF/GIF output: PNG. JPEG transparency: white.", style="Muted.TLabel", wraplength=760).pack(anchor="w", padx=12, pady=6)
image_drop = tk.Label(image_tab, text="DROP ONE OR MORE IMAGE FILES HERE", bg="#2b2b2b", fg="#bdbdbd", height=3, relief="ridge", bd=2)
image_drop.pack(fill="x", padx=12, pady=6)
if DND_AVAILABLE:
    image_drop.drop_target_register(DND_FILES)
    image_drop.dnd_bind("<<Drop>>", on_image_drop)
else:
    image_drop.config(text="Use Add image files (drag & drop requires tkinterdnd2)")
image_list = ttk.Frame(image_tab)
image_list.pack(fill="both", expand=True, padx=10, pady=6)
image_canvas = tk.Canvas(image_list, bg=BG_MAIN, highlightthickness=0)
image_scroll = ttk.Scrollbar(image_list, orient="vertical", command=image_canvas.yview)
image_canvas.configure(yscrollcommand=image_scroll.set)
image_scroll.pack(side="right", fill="y")
image_canvas.pack(side="left", fill="both", expand=True)
image_tasks_container = ttk.Frame(image_canvas)
image_window = image_canvas.create_window((0, 0), window=image_tasks_container, anchor="nw")
image_tasks_container.bind("<Configure>", lambda _: image_canvas.configure(scrollregion=image_canvas.bbox("all")))
image_canvas.bind("<Configure>", lambda event: image_canvas.itemconfig(image_window, width=event.width))
bind_mousewheel_to_canvas(image_canvas, image_list)

# ---------------- PDF Compressor Tab ----------------
pdf_input_var = tk.StringVar()
pdf_target_mb_var = tk.StringVar(value="25")
pdf_output_dir_var = tk.StringVar(value=output_default)
pdf_status_var = tk.StringVar(value="Ready")

pdf_wrap = ttk.Frame(pdf_tab, padding=(14, 12))
pdf_wrap.pack(fill="both", expand=True)

ttk.Label(pdf_wrap, text="Compress a PDF to a target size", font=("Segoe UI", 12, "bold")).pack(anchor="w")
ttk.Label(
    pdf_wrap,
    text="The result is best effort: complex PDFs may not fit below the requested size without visible quality loss.",
    style="Muted.TLabel",
).pack(anchor="w", pady=(4, 16))

pdf_file_row = ttk.Frame(pdf_wrap)
pdf_file_row.pack(fill="x", pady=(0, 10))
ttk.Label(pdf_file_row, text="PDF file", width=18).pack(side="left")
ttk.Entry(pdf_file_row, textvariable=pdf_input_var).pack(side="left", fill="x", expand=True, padx=(0, 8))
ttk.Button(pdf_file_row, text="Browse", command=choose_pdf_file).pack(side="left")

pdf_target_row = ttk.Frame(pdf_wrap)
pdf_target_row.pack(fill="x", pady=(0, 10))
ttk.Label(pdf_target_row, text="Target size (MB)", width=18).pack(side="left")
ttk.Entry(pdf_target_row, textvariable=pdf_target_mb_var, width=10).pack(side="left")
ttk.Label(pdf_target_row, text="Example: 25", style="Muted.TLabel").pack(side="left", padx=(8, 0))

pdf_output_row = ttk.Frame(pdf_wrap)
pdf_output_row.pack(fill="x", pady=(0, 16))
ttk.Label(pdf_output_row, text="Output folder", width=18).pack(side="left")
ttk.Entry(pdf_output_row, textvariable=pdf_output_dir_var).pack(side="left", fill="x", expand=True, padx=(0, 8))
ttk.Button(pdf_output_row, text="Browse", command=choose_pdf_output_folder).pack(side="left")

pdf_drop = tk.Label(
    pdf_wrap,
    text="DROP A PDF FILE HERE",
    font=("Segoe UI", 11, "bold"),
    fg="#bdbdbd",
    bg="#2b2b2b",
    height=3,
    relief="ridge",
    bd=2,
)
pdf_drop.pack(fill="x", pady=(0, 14))

if DND_AVAILABLE:
    pdf_drop.drop_target_register(DND_FILES)
    pdf_drop.dnd_bind("<<Drop>>", on_pdf_drop)
else:
    pdf_drop.config(text="Drag & drop unavailable (install tkinterdnd2)")

pdf_compress_btn = ttk.Button(pdf_wrap, text="Compress PDF", command=start_pdf_compression, style="Accent.TButton")
pdf_compress_btn.pack(anchor="w", pady=(0, 12))
pdf_progress = ttk.Progressbar(pdf_wrap, maximum=100, value=0)
pdf_progress.pack(fill="x", pady=(0, 8))
ttk.Label(pdf_wrap, textvariable=pdf_status_var, style="Muted.TLabel").pack(anchor="w")

# ---------------- YouTube Downloader Tab ----------------
yt_url_var = tk.StringVar()
yt_media_var = tk.StringVar(value=get_config_value("yt_default_mode", "Video"))
yt_resolution_var = tk.StringVar(value=get_config_value("yt_default_resolution", "Best available"))
yt_status_var = tk.StringVar(value="Idle")

yt_wrap = ttk.Frame(youtube_tab, padding=(14, 12))
yt_wrap.pack(fill="both", expand=True)

ttk.Label(yt_wrap, text="YouTube URL", font=("Segoe UI", 10, "bold")).pack(anchor="w")
yt_url_entry = ttk.Entry(yt_wrap, textvariable=yt_url_var)
yt_url_entry.pack(fill="x", pady=(4, 12))

controls = ttk.Frame(yt_wrap)
controls.pack(fill="x", pady=(0, 10))

ttk.Label(controls, text="Type").grid(row=0, column=0, sticky="w")
yt_type_combo = ttk.Combobox(
    controls,
    textvariable=yt_media_var,
    values=["Video", "Audio"],
    state="readonly",
    width=14,
)
yt_type_combo.grid(row=1, column=0, sticky="w", padx=(0, 12), pady=(4, 0))

ttk.Label(controls, text="Resolution").grid(row=0, column=1, sticky="w")
yt_res_combo = ttk.Combobox(
    controls,
    textvariable=yt_resolution_var,
    values=list(RESOLUTION_MAP.keys()),
    state="readonly",
    width=20,
)
yt_res_combo.grid(row=1, column=1, sticky="w", pady=(4, 0))

yt_download_btn = ttk.Button(yt_wrap, text="Download from URL", command=start_youtube_download)
yt_download_btn.pack(anchor="w", pady=(0, 10))

yt_progress = ttk.Progressbar(yt_wrap, maximum=100, value=0)
yt_progress.pack(fill="x", pady=(4, 8))

ttk.Label(yt_wrap, textvariable=yt_status_var, foreground="#bdbdbd").pack(anchor="w")

if not YTDLP_AVAILABLE:
    yt_status_var.set("yt-dlp missing. Install: pip install yt-dlp")
elif not resolve_ffmpeg():
    yt_status_var.set("Tip: set ffmpeg.exe for best format merge/audio conversion")

# ---------------- Channel Playlist Tab ----------------
channel_url_var = tk.StringVar(value="https://www.youtube.com/@dominikandorka")
channel_status_var = tk.StringVar(value="Idle")
channel_resolution_var = tk.StringVar(value=get_config_value("yt_default_resolution", "Best available"))
channel_bulk_mode_var = tk.StringVar(value="Video (MP4)")

channel_main = ttk.Frame(channel_tab, padding=(12, 10))
channel_main.pack(fill="both", expand=True)

channel_top = ttk.Frame(channel_main)
channel_top.pack(fill="x", pady=(0, 8))

ttk.Label(channel_top, text="Channel URL (@name, /channel/, /c/)", font=("Segoe UI", 10, "bold")).pack(anchor="w")
channel_url_entry = ttk.Entry(channel_top, textvariable=channel_url_var)
channel_url_entry.pack(fill="x", pady=(4, 6))

channel_controls = ttk.Frame(channel_top)
channel_controls.pack(fill="x")

channel_load_btn = ttk.Button(channel_controls, text="Fetch Public Playlists", command=start_channel_fetch_playlists, style="Accent.TButton")
channel_load_btn.pack(side="left", padx=(0, 8))

ttk.Label(channel_controls, text="Resolution").pack(side="left", padx=(6, 6))
channel_res_combo = ttk.Combobox(
    channel_controls,
    textvariable=channel_resolution_var,
    values=list(RESOLUTION_MAP.keys()),
    state="readonly",
    width=18,
)
channel_res_combo.pack(side="left")

channel_bulk_controls = ttk.Frame(channel_top)
channel_bulk_controls.pack(fill="x", pady=(8, 0))

ttk.Label(channel_bulk_controls, text="Whole Playlist", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 8))

channel_bulk_mode_combo = ttk.Combobox(
    channel_bulk_controls,
    textvariable=channel_bulk_mode_var,
    values=list(CHANNEL_BULK_MODE_MAP.keys()),
    state="readonly",
    width=20,
)
channel_bulk_mode_combo.pack(side="left", padx=(0, 8))

channel_bulk_run_btn = ttk.Button(
    channel_bulk_controls,
    text="Run",
    command=start_channel_bulk_action,
    style="Accent.TButton",
)
channel_bulk_run_btn.pack(side="left", padx=(0, 10))

ttk.Label(
    channel_bulk_controls,
    text="Select playlist first, then run action",
    foreground="#bdbdbd",
).pack(side="left")

channel_split = ttk.Frame(channel_main)
channel_split.pack(fill="both", expand=True)

left_panel = ttk.Frame(channel_split)
left_panel.pack(side="left", fill="y", padx=(0, 10))

ttk.Label(left_panel, text="Playlists", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
channel_playlist_listbox = tk.Listbox(
    left_panel,
    width=38,
    height=20,
    bg=BG_INPUT,
    fg=FG_MAIN,
    selectbackground=ACCENT_DARK,
    selectforeground="#ffffff",
    activestyle="none",
    relief="solid",
    bd=1,
)
channel_playlist_listbox.pack(side="left", fill="y")
channel_playlist_scroll = ttk.Scrollbar(left_panel, orient="vertical", command=channel_playlist_listbox.yview)
channel_playlist_scroll.pack(side="right", fill="y")
channel_playlist_listbox.configure(yscrollcommand=channel_playlist_scroll.set)
channel_playlist_listbox.bind("<<ListboxSelect>>", start_channel_load_videos_for_selected)

right_panel = ttk.Frame(channel_split)
right_panel.pack(side="left", fill="both", expand=True)

ttk.Label(right_panel, text="Videos In Selected Playlist", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))

channel_video_canvas = tk.Canvas(right_panel, bg=BG_SURFACE, highlightthickness=0)
channel_video_scroll = ttk.Scrollbar(right_panel, orient="vertical", command=channel_video_canvas.yview)
channel_video_canvas.configure(yscrollcommand=channel_video_scroll.set)
channel_video_scroll.pack(side="right", fill="y")
channel_video_canvas.pack(side="left", fill="both", expand=True)

channel_video_rows_wrap = ttk.Frame(channel_video_canvas)
channel_video_window = channel_video_canvas.create_window((0, 0), window=channel_video_rows_wrap, anchor="nw")

def on_channel_rows_configure(_):
    channel_video_canvas.configure(scrollregion=channel_video_canvas.bbox("all"))

def on_channel_canvas_configure(event):
    channel_video_canvas.itemconfig(channel_video_window, width=event.width)

channel_video_rows_wrap.bind("<Configure>", on_channel_rows_configure)
channel_video_canvas.bind("<Configure>", on_channel_canvas_configure)
bind_mousewheel_to_canvas(channel_video_canvas, right_panel)


def clear_channel_video_rows():
    channel_thumb_labels.clear()
    channel_thumb_images.clear()
    for widget in channel_video_rows_wrap.winfo_children():
        widget.destroy()


def populate_channel_video_rows(videos):
    clear_channel_video_rows()

    if not videos:
        ttk.Label(channel_video_rows_wrap, text="No videos found in this playlist.", foreground="#bdbdbd").pack(
            anchor="w", padx=6, pady=6
        )
        return

    for idx, video in enumerate(videos):
        vid = video.get("id", "")
        title = video.get("title", "Untitled video")
        url = video.get("url", "")
        thumb = video.get("thumbnail", "")

        row = ttk.Frame(channel_video_rows_wrap, padding=(6, 6))
        row.pack(fill="x", padx=4, pady=3)
        row.columnconfigure(1, weight=1)

        thumb_wrap = tk.Frame(
            row,
            width=CHANNEL_THUMBNAIL_SIZE[0],
            height=CHANNEL_THUMBNAIL_SIZE[1],
            bg="#2b2b2b",
            highlightthickness=1,
            highlightbackground="#444444",
        )
        thumb_wrap.grid(row=0, column=0, rowspan=2, sticky="nw", padx=(0, 8))
        thumb_wrap.grid_propagate(False)

        thumb_label = tk.Label(
            thumb_wrap,
            text="thumb",
            bg="#2b2b2b",
            fg="#bdbdbd",
            anchor="center",
        )
        thumb_label.pack(fill="both", expand=True)
        channel_thumb_labels[idx] = thumb_label

        ttk.Label(row, text=title, wraplength=520).grid(row=0, column=1, sticky="w")
        btns = ttk.Frame(row)
        btns.grid(row=1, column=1, sticky="w", pady=(4, 0))

        ttk.Button(
            btns,
            text="Download",
            style="Accent.TButton",
            command=lambda _u=url, _t=title: start_channel_video_download(_u, _t, compressed=False),
        ).pack(side="left", padx=(0, 6))

        ttk.Button(
            btns,
            text="Compressed",
            command=lambda _u=url, _t=title: start_channel_video_download(_u, _t, compressed=True),
        ).pack(side="left")

        if PIL_AVAILABLE:
            threading.Thread(target=thumbnail_worker, args=(idx, vid, thumb), daemon=True).start()

ttk.Label(channel_main, textvariable=channel_status_var, foreground="#bdbdbd").pack(anchor="w", pady=(8, 0))

# ---------------- Queue Manager Tab ----------------
queue_summary_var = tk.StringVar(value="Events: 0")

queue_wrap = ttk.Frame(queue_tab, padding=(14, 12))
queue_wrap.pack(fill="both", expand=True)

queue_top = ttk.Frame(queue_wrap)
queue_top.pack(fill="x", pady=(0, 8))
ttk.Label(queue_top, text="Recent Jobs", font=("Segoe UI", 11, "bold")).pack(side="left")
ttk.Label(queue_top, textvariable=queue_summary_var, style="Muted.TLabel").pack(side="left", padx=(10, 0))
ttk.Button(queue_top, text="Clear", command=clear_queue_events).pack(side="right")

queue_tree = ttk.Treeview(
    queue_wrap,
    columns=("time", "source", "item", "status", "details"),
    show="headings",
    height=18,
)
queue_tree.heading("time", text="Time")
queue_tree.heading("source", text="Source")
queue_tree.heading("item", text="Item")
queue_tree.heading("status", text="Status")
queue_tree.heading("details", text="Details")
queue_tree.column("time", width=80, anchor="w")
queue_tree.column("source", width=100, anchor="w")
queue_tree.column("item", width=220, anchor="w")
queue_tree.column("status", width=90, anchor="w")
queue_tree.column("details", width=330, anchor="w")

queue_scroll = ttk.Scrollbar(queue_wrap, orient="vertical", command=queue_tree.yview)
queue_tree.configure(yscrollcommand=queue_scroll.set)
queue_scroll.pack(side="right", fill="y")
queue_tree.pack(side="left", fill="both", expand=True)

# ---------------- Presets Tab ----------------
compress_preset_var = tk.StringVar(value=get_config_value("compress_preset", "Balanced"))
preset_yt_mode_var = tk.StringVar(value=get_config_value("yt_default_mode", "Video"))
preset_yt_res_var = tk.StringVar(value=get_config_value("yt_default_resolution", "Best available"))

presets_wrap = ttk.Frame(presets_tab, padding=(14, 12))
presets_wrap.pack(fill="both", expand=True)

ttk.Label(presets_wrap, text="Default Presets", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 10))

row1 = ttk.Frame(presets_wrap)
row1.pack(fill="x", pady=(0, 8))
ttk.Label(row1, text="Compression preset", width=20).pack(side="left")
ttk.Combobox(
    row1,
    textvariable=compress_preset_var,
    values=list(COMPRESS_PRESETS.keys()),
    state="readonly",
    width=24,
).pack(side="left")

row2 = ttk.Frame(presets_wrap)
row2.pack(fill="x", pady=(0, 8))
ttk.Label(row2, text="YouTube default mode", width=20).pack(side="left")
ttk.Combobox(
    row2,
    textvariable=preset_yt_mode_var,
    values=["Video", "Audio"],
    state="readonly",
    width=24,
).pack(side="left")

row3 = ttk.Frame(presets_wrap)
row3.pack(fill="x", pady=(0, 12))
ttk.Label(row3, text="YouTube default resolution", width=20).pack(side="left")
ttk.Combobox(
    row3,
    textvariable=preset_yt_res_var,
    values=list(RESOLUTION_MAP.keys()),
    state="readonly",
    width=24,
).pack(side="left")

ttk.Button(presets_wrap, text="Apply Presets", style="Accent.TButton", command=apply_presets).pack(anchor="w")

ttk.Label(
    presets_wrap,
    text="Presets affect new jobs only. Running jobs keep their current settings.",
    style="Muted.TLabel",
).pack(anchor="w", pady=(10, 0))

# ---------------- Health Check Tab ----------------
health_status_var = tk.StringVar(value="Idle")

health_wrap = ttk.Frame(health_tab, padding=(14, 12))
health_wrap.pack(fill="both", expand=True)

health_top = ttk.Frame(health_wrap)
health_top.pack(fill="x", pady=(0, 8))
ttk.Label(health_top, text="System Health", font=("Segoe UI", 11, "bold")).pack(side="left")
health_run_btn = ttk.Button(health_top, text="Run Health Check", style="Accent.TButton", command=start_health_check)
health_run_btn.pack(side="right")
ttk.Label(health_top, textvariable=health_status_var, style="Muted.TLabel").pack(side="right", padx=(0, 10))

health_tree = ttk.Treeview(
    health_wrap,
    columns=("check", "status", "details"),
    show="headings",
    height=16,
)
health_tree.heading("check", text="Check")
health_tree.heading("status", text="Status")
health_tree.heading("details", text="Details")
health_tree.column("check", width=220, anchor="w")
health_tree.column("status", width=90, anchor="w")
health_tree.column("details", width=510, anchor="w")

health_scroll = ttk.Scrollbar(health_wrap, orient="vertical", command=health_tree.yview)
health_tree.configure(yscrollcommand=health_scroll.set)
health_scroll.pack(side="right", fill="y")
health_tree.pack(side="left", fill="both", expand=True)

if not PIL_AVAILABLE:
    channel_status_var.set("Tip: install Pillow for thumbnails (py -m pip install Pillow)")

refresh_queue_manager_view()

if YTDLP_AVAILABLE and channel_url_var.get().strip():
    root.after(350, start_channel_fetch_playlists)

status_label = ttk.Label(root, text="Ready", foreground="#aaaaaa")
status_label.pack(fill="x", padx=12, pady=(0, 10))

if resolve_ffmpeg():
    set_global_status("Ready", "#aaaaaa")
else:
    set_global_status("FFmpeg missing. Click 'Set FFmpeg EXE'.", "#ff8080")

process_ui_queue()
root.mainloop()
