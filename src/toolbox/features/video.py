"""MP4 compression and its workspace."""

import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from toolbox.constants import COMPRESS_PRESETS
from toolbox.dependencies import DND_AVAILABLE, DND_FILES
from toolbox.ui.theme import SURFACE as BG_SURFACE
from toolbox.ui.theme import card, drop_area, empty_state, section


class VideoTools:
    """MP4 compression and its workspace."""

    def build_video_page(self):
        self.video_settings = card(self.compressor_tab)
        self.video_settings.pack(side="right", fill="y", padx=(14, 0))
        self.video_settings.configure(width=250)
        self.video_settings.pack_propagate(False)
        section(
            self.video_settings,
            "Compression settings",
            "Choose a target before adding files. Compression starts automatically.",
        )
        self.video_work = card(self.compressor_tab)
        self.video_work.pack(side="left", fill="both", expand=True)
        self.compressor_top = ttk.Frame(self.video_work)
        self.compressor_top.pack(fill="x", pady=(0, 16))
        ttk.Button(
            self.compressor_top,
            text="+  Add MP4 files",
            command=self.choose_files,
            style="Accent.TButton",
        ).pack(side="left", padx=(0, 6))
        ttk.Button(self.compressor_top, text="Download All", command=self.download_all).pack(
            side="left"
        )
        self.compressor_target_row = ttk.Frame(self.video_settings)
        self.compressor_target_row.pack(fill="x")
        ttk.Checkbutton(
            self.compressor_target_row, text="Brutal target mode", variable=self.extreme_mode_var
        ).pack(anchor="w")
        ttk.Label(self.compressor_target_row, text="Target size (MB)", style="Muted.TLabel").pack(
            anchor="w", pady=(18, 8)
        )
        ttk.Entry(self.compressor_target_row, textvariable=self.target_size_mb_var).pack(fill="x")
        ttk.Label(self.compressor_target_row, text="Example: 2.5", style="Muted.TLabel").pack(
            anchor="w", pady=(8, 24)
        )
        ttk.Separator(self.video_settings).pack(fill="x", pady=(0, 18))
        ttk.Label(self.video_settings, text="MP4 VIDEO", style="Section.TLabel").pack(anchor="w")
        ttk.Label(
            self.video_settings,
            text="Add multiple files or drop them into the workspace. Each job shows its progress and output actions.",
            style="Muted.TLabel",
            wraplength=208,
            justify="left",
        ).pack(anchor="w", pady=10)
        ttk.Button(
            self.video_settings, text="Manage presets  →", command=lambda: self.shell.select(7)
        ).pack(fill="x", pady=(12, 0))
        self.drop = drop_area(
            self.video_work, "Drop MP4 files here or click to browse", self.choose_files
        )
        self.drop.pack(pady=(0, 18), fill="x")
        if DND_AVAILABLE:
            self.drop.drop_target_register(DND_FILES)
            self.drop.dnd_bind("<<Drop>>", self.on_drop)
        else:
            self.drop.config(text="+   Click to add MP4 files")
        section(self.video_work, "Files & progress")
        self.list_wrap = ttk.Frame(self.video_work)
        self.list_wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(self.list_wrap, bg=BG_SURFACE, highlightthickness=0)
        self.scroll = ttk.Scrollbar(self.list_wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        empty_state(
            self.canvas,
            "Your video workspace is ready",
            "Add MP4 files above to start compressing.\nProgress and finished files will appear here.",
        )
        self.tasks_container = ttk.Frame(self.canvas)
        self.canvas_window = self.canvas.create_window(
            (0, 0), window=self.tasks_container, anchor="nw"
        )
        self.tasks_container.bind("<Configure>", self.on_container_configure)
        self.canvas.bind("<Configure>", self.on_canvas_configure)
        self.bind_mousewheel_to_canvas(self.canvas, self.list_wrap)

    def get_duration_seconds(self, input_file, ffprobe_executable):
        if not ffprobe_executable:
            return 0.0
        cmd = [
            ffprobe_executable,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nokey=1:noprint_wrappers=1",
            str(input_file),
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            return float(result.stdout.strip())
        except Exception:
            return 0.0

    def get_compression_target_bytes(self):
        if not hasattr(self, "extreme_mode_var") or not self.extreme_mode_var.get():
            return (0, None)
        raw = ""
        if hasattr(self, "target_size_mb_var"):
            raw = self.target_size_mb_var.get().strip()
        if not raw:
            return (None, "Brutal mode is ON, set a target size in MB.")
        try:
            target_mb = float(raw.replace(",", "."))
        except ValueError:
            return (None, "Target size must be a number (MB).")
        if target_mb <= 0:
            return (None, "Target size must be greater than 0 MB.")
        return (int(target_mb * 1024 * 1024), None)

    def build_compression_passes(self, base_preset, use_brutal_mode):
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

            passes.extend(
                [
                    {
                        "scale": s(1280),
                        "crf": min(36, base["crf"] + 4),
                        "preset": "slow",
                        "audio_k": max(64, min(base["audio_k"], 96)),
                        "vcodec": "libx264",
                    },
                    {
                        "scale": s(960),
                        "crf": min(40, base["crf"] + 8),
                        "preset": "slow",
                        "audio_k": 64,
                        "vcodec": "libx264",
                    },
                    {
                        "scale": s(720),
                        "crf": min(44, base["crf"] + 12),
                        "preset": "slow",
                        "audio_k": 48,
                        "vcodec": "libx264",
                    },
                    {
                        "scale": s(540),
                        "crf": min(48, base["crf"] + 15),
                        "preset": "slower",
                        "audio_k": 40,
                        "vcodec": "libx264",
                    },
                    {
                        "scale": s(480),
                        "crf": 50,
                        "preset": "slower",
                        "audio_k": 32,
                        "vcodec": "libx264",
                    },
                    {
                        "scale": s(480),
                        "crf": 32,
                        "preset": "slow",
                        "audio_k": 32,
                        "vcodec": "libx265",
                    },
                    {
                        "scale": s(360),
                        "crf": 36,
                        "preset": "slow",
                        "audio_k": 24,
                        "vcodec": "libx265",
                    },
                    {
                        "scale": s(240),
                        "crf": 40,
                        "preset": "slow",
                        "audio_k": 24,
                        "vcodec": "libx265",
                    },
                ]
            )
        deduped = []
        seen = set()
        for item in passes:
            key = (item["scale"], item["crf"], item["preset"], item["audio_k"], item["vcodec"])
            if key in seen:
                continue
            seen.add(key)
            deduped.append(item)
        return deduped

    def run_compression_pass(
        self,
        ffmpeg_executable,
        src_path,
        out_path,
        duration,
        params,
        progress_callback=None,
        progress_weight=1.0,
        progress_offset=0.0,
    ):
        cmd = [
            ffmpeg_executable,
            "-y",
            "-v",
            "error",
            "-i",
            str(src_path),
            "-vf",
            f"scale=min({params['scale']}\\,iw):-2",
            "-c:v",
            params["vcodec"],
            "-crf",
            str(params["crf"]),
            "-preset",
            params["preset"],
            "-c:a",
            "aac",
            "-b:a",
            f"{params['audio_k']}k",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            "-progress",
            "pipe:1",
            "-nostats",
            str(out_path),
        ]
        process = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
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
                        sec = float(value) / 1000000.0
                        pass_pct = max(0.0, min(100.0, sec / duration * 100.0))
                        overall = progress_offset + pass_pct / 100.0 * progress_weight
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
        return (rc, last_lines)

    def compress_with_strategy(
        self, src_path, output_path, progress_callback=None, status_callback=None
    ):
        ffmpeg_executable = self.resolve_ffmpeg()
        if not ffmpeg_executable:
            raise RuntimeError("Set ffmpeg.exe first.")
        target_bytes, target_error = self.get_compression_target_bytes()
        if target_error:
            raise RuntimeError(target_error)
        use_brutal_mode = bool(target_bytes and target_bytes > 0)
        preset = self.get_selected_compress_preset()
        passes = self.build_compression_passes(preset, use_brutal_mode)
        duration = self.get_duration_seconds(src_path, self.resolve_ffprobe(ffmpeg_executable))
        best_path = None
        best_size = None
        best_idx = -1
        errors = []
        total = len(passes)
        for idx, params in enumerate(passes, start=1):
            if status_callback:
                codec = params["vcodec"].replace("lib", "").upper()
                status_callback(
                    f"Pass {idx}/{total} ({codec}, CRF {params['crf']}, {params['scale']}p)"
                )
            attempt_path = (
                output_path.parent / f".{output_path.stem}.pass_{idx}{output_path.suffix}"
            )
            weight = 100.0 / total
            offset = (idx - 1) * weight
            rc, last_lines = self.run_compression_pass(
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
                status_callback(f"Pass {idx}/{total}: {self.format_bytes_human(size_now)}")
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

    def start_compression(self, tid):
        t = threading.Thread(target=self.compress_worker, args=(tid,), daemon=True)
        t.start()

    def compress_worker(self, tid):
        task = self.tasks.get(tid)
        if not task:
            return
        target_bytes, target_error = self.get_compression_target_bytes()
        if target_error:
            self.ui_queue.put(("error", tid, target_error))
            return
        mode_label = "Brutal target" if target_bytes else "Preset"
        self.log_queue_event("Compressor", task["input"].name, "Started", mode_label)
        ffmpeg_executable = self.resolve_ffmpeg()
        if not ffmpeg_executable:
            self.ui_queue.put(("error", tid, "Set ffmpeg.exe first."))
            return
        out_dir = (
            Path(self.output_dir_var.get().strip())
            if self.output_dir_var.get().strip()
            else Path.home() / "Desktop"
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.unique_output_path(out_dir, task["input"].stem)
        try:
            self.ui_queue.put(("start", tid, "Compressing"))
            result = self.compress_with_strategy(
                task["input"],
                output_path,
                progress_callback=lambda pct: self.ui_queue.put(("progress", tid, pct)),
                status_callback=lambda msg: self.ui_queue.put(("status", tid, msg)),
            )
            note = ""
            if result["target_bytes"]:
                target_label = self.format_bytes_human(result["target_bytes"])
                best_label = self.format_bytes_human(result["best_size"])
                if result["met_target"]:
                    note = f"Target reached: {best_label} (<= {target_label})"
                else:
                    note = f"Best effort: {best_label} (target {target_label} not reached)"
            self.log_queue_event("Compressor", task["input"].name, "Done", str(output_path))
            self.ui_queue.put(("done", tid, str(output_path), note))
        except FileNotFoundError:
            self.log_queue_event("Compressor", task["input"].name, "Failed", "ffmpeg.exe not found")
            self.ui_queue.put(("error", tid, "ffmpeg.exe not found"))
        except Exception as ex:
            self.log_queue_event("Compressor", task["input"].name, "Failed", str(ex))
            self.ui_queue.put(("error", tid, str(ex)))

    def choose_files(self):
        selected = filedialog.askopenfilenames(
            title="Select MP4 files", filetypes=[("MP4 Video", "*.mp4")]
        )
        for path in selected:
            self.add_task(path)

    def clear_tasks(self):
        for tid in [tid for tid, task in self.tasks.items() if task.get("media") != "image"]:
            del self.tasks[tid]
        for widget in self.tasks_container.winfo_children():
            widget.destroy()
        self.canvas.empty_label.place(relx=0.5, rely=0.46, anchor="center")

    def on_drop(self, event):
        self.clear_tasks()
        paths = self.normalize_dropped_paths(event.data)
        for p in paths:
            self.add_task(p)

    def get_selected_compress_preset(self):
        selected = "Balanced"
        if hasattr(self, "compress_preset_var"):
            selected = self.compress_preset_var.get().strip() or "Balanced"
        selected = selected if selected in COMPRESS_PRESETS else "Balanced"
        return COMPRESS_PRESETS[selected]

    def on_container_configure(self, _):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def on_canvas_configure(self, event):
        self.canvas.itemconfig(self.canvas_window, width=event.width)
