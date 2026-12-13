"""YouTube video and audio downloads."""

import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from toolbox.constants import RESOLUTION_MAP
from toolbox.dependencies import YTDLP_AVAILABLE, yt_dlp
from toolbox.ui.theme import MUTED as FG_MUTED
from toolbox.ui.theme import card, guide_panel, section


class YouTubeTools:
    """YouTube video and audio downloads."""

    def build_youtube_page(self):
        self.yt_url_var = tk.StringVar()
        self.yt_media_var = tk.StringVar(value=self.get_config_value("yt_default_mode", "Video"))
        self.yt_resolution_var = tk.StringVar(
            value=self.get_config_value("yt_default_resolution", "Best available")
        )
        self.yt_status_var = tk.StringVar(value="Idle")
        guide_panel(
            self.youtube_tab,
            "From URL to file",
            [
                ("Paste a link", "Use the URL of the video you want to save."),
                ("Make it yours", "Choose video or audio and your preferred resolution."),
                ("Save locally", "Downloads go to the shared output folder below."),
            ],
            "For a whole collection, open Channel playlists from the sidebar.",
        )
        self.yt_wrap = card(self.youtube_tab, padding=22)
        self.yt_wrap.pack(fill="both", expand=True)
        section(self.yt_wrap, "Download settings")
        ttk.Label(self.yt_wrap, text="YouTube URL", style="Muted.TLabel").pack(
            anchor="w", pady=(16, 0)
        )
        self.yt_url_entry = ttk.Entry(self.yt_wrap, textvariable=self.yt_url_var)
        self.yt_url_entry.pack(fill="x", pady=(8, 24))
        self.controls = ttk.Frame(self.yt_wrap)
        self.controls.pack(fill="x", pady=(0, 24))
        ttk.Label(self.controls, text="Type").grid(row=0, column=0, sticky="w")
        self.yt_type_combo = ttk.Combobox(
            self.controls,
            textvariable=self.yt_media_var,
            values=["Video", "Audio"],
            state="readonly",
            width=14,
        )
        self.yt_type_combo.grid(row=1, column=0, sticky="w", padx=(0, 12), pady=(4, 0))
        ttk.Label(self.controls, text="Resolution").grid(row=0, column=1, sticky="w")
        self.yt_res_combo = ttk.Combobox(
            self.controls,
            textvariable=self.yt_resolution_var,
            values=list(RESOLUTION_MAP.keys()),
            state="readonly",
            width=20,
        )
        self.yt_res_combo.grid(row=1, column=1, sticky="w", pady=(4, 0))
        self.yt_download_btn = ttk.Button(
            self.yt_wrap,
            text="Download from URL",
            command=self.start_youtube_download,
            style="Accent.TButton",
        )
        self.yt_download_btn.pack(anchor="w", pady=(0, 10))
        self.yt_progress = ttk.Progressbar(self.yt_wrap, maximum=100, value=0)
        self.yt_progress.pack(fill="x", pady=(4, 8))
        ttk.Label(self.yt_wrap, textvariable=self.yt_status_var, foreground=FG_MUTED).pack(
            anchor="w"
        )
        if not YTDLP_AVAILABLE:
            self.yt_status_var.set("yt-dlp missing. Install: pip install yt-dlp")
        elif not self.resolve_ffmpeg():
            self.yt_status_var.set("Tip: set ffmpeg.exe for best format merge/audio conversion")

    def build_video_ydl_options(
        self, out_dir, cap, has_ffmpeg, ffmpeg_executable, progress_hook=None
    ):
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
                opts["format"] = (
                    f"bestvideo[height<={cap}]+bestaudio[ext=m4a]/best[height<={cap}][ext=mp4]/best[height<={cap}]"
                )
            else:
                opts["format"] = "bestvideo+bestaudio[ext=m4a]/best[ext=mp4]/best"
            opts["merge_output_format"] = "mp4"
            opts["ffmpeg_location"] = ffmpeg_executable
            opts["postprocessors"] = [{"key": "FFmpegVideoConvertor", "preferedformat": "mp4"}]
            opts["postprocessor_args"] = [
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
            ]
        elif cap == "worst":
            opts["format"] = "worst[acodec!=none]/worst"
        elif isinstance(cap, int):
            opts["format"] = f"best[height<={cap}][acodec!=none]/best[height<={cap}]/best"
        else:
            opts["format"] = "best[acodec!=none]/best"
        return opts

    def find_downloaded_path(self, info):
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

    def compress_existing_video(self, input_path):
        src = Path(input_path)
        if not src.exists():
            raise RuntimeError("Downloaded file is missing.")
        out_dir = (
            Path(self.output_dir_var.get().strip())
            if self.output_dir_var.get().strip()
            else Path.home() / "Desktop"
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.unique_output_path(out_dir, src.stem)
        result = self.compress_with_strategy(
            src,
            output_path,
            progress_callback=lambda pct: self.ui_queue.put(
                ("ch_status", f"Compressing... {pct:.0f}%")
            ),
            status_callback=lambda msg: self.ui_queue.put(("ch_status", msg)),
        )
        if result["target_bytes"]:
            target_label = self.format_bytes_human(result["target_bytes"])
            best_label = self.format_bytes_human(result["best_size"])
            if result["met_target"]:
                self.ui_queue.put(
                    ("ch_status", f"Target reached: {best_label} (<= {target_label})")
                )
            else:
                self.ui_queue.put(
                    ("ch_status", f"Best effort: {best_label} (target {target_label} not reached)")
                )
        return result["output"]

    def start_youtube_download(self):
        if self.yt_download_running:
            self.set_global_status("A YouTube download is already running.", "#ffcc66")
            return
        url = self.yt_url_var.get().strip()
        if not url:
            self.set_global_status("Paste a YouTube URL first.", "#ff8080")
            return
        media_mode = self.yt_media_var.get().strip() or "Video"
        resolution_label = self.yt_resolution_var.get().strip() or "Best available"
        self.yt_download_running = True
        self.yt_download_btn.config(state="disabled")
        self.yt_progress["value"] = 0
        self.yt_status_var.set("Starting download...")
        self.log_queue_event("YouTube", url, "Started", f"{media_mode} @ {resolution_label}")
        self.set_global_status("YouTube download started.", "#7CFC00")
        worker = threading.Thread(
            target=self.youtube_download_worker,
            args=(url, media_mode, resolution_label),
            daemon=True,
        )
        worker.start()

    def youtube_download_worker(self, url, media_mode, resolution_label):
        if not YTDLP_AVAILABLE:
            self.ui_queue.put(("yt_error", "Missing dependency: pip install yt-dlp"))
            return
        out_dir = (
            Path(self.output_dir_var.get().strip())
            if self.output_dir_var.get().strip()
            else Path.home() / "Desktop"
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        ffmpeg_executable = self.resolve_ffmpeg()
        has_ffmpeg = bool(ffmpeg_executable)
        cap = RESOLUTION_MAP.get(resolution_label)

        def progress_hook(data):
            status = data.get("status")
            if status == "downloading":
                downloaded = data.get("downloaded_bytes", 0)
                total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                if total:
                    pct = max(0.0, min(100.0, downloaded / total * 100.0))
                    self.ui_queue.put(("yt_progress", pct))
                    self.ui_queue.put(("yt_status", f"Downloading... {pct:.0f}%"))
                else:
                    self.ui_queue.put(("yt_status", "Downloading..."))
            elif status == "finished":
                self.ui_queue.put(("yt_progress", 100.0))
                self.ui_queue.put(("yt_status", "Finalizing file..."))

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
                ydl_opts["postprocessors"] = [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "192",
                    }
                ]
        elif has_ffmpeg:
            if cap == "worst":
                ydl_opts["format"] = "worstvideo+worstaudio[ext=m4a]/worst[ext=mp4]/worst"
            elif isinstance(cap, int):
                ydl_opts["format"] = (
                    f"bestvideo[height<={cap}]+bestaudio[ext=m4a]/best[height<={cap}][ext=mp4]/best[height<={cap}]"
                )
            else:
                ydl_opts["format"] = "bestvideo+bestaudio[ext=m4a]/best[ext=mp4]/best"
            ydl_opts["merge_output_format"] = "mp4"
            ydl_opts["ffmpeg_location"] = ffmpeg_executable
            ydl_opts["postprocessors"] = [{"key": "FFmpegVideoConvertor", "preferedformat": "mp4"}]
            ydl_opts["postprocessor_args"] = [
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
            ]
        elif cap == "worst":
            ydl_opts["format"] = "worst[acodec!=none]/worst"
        elif isinstance(cap, int):
            ydl_opts["format"] = f"best[height<={cap}][acodec!=none]/best[height<={cap}]/best"
        else:
            ydl_opts["format"] = "best[acodec!=none]/best"
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            self.log_queue_event("YouTube", url, "Done", str(out_dir))
            self.ui_queue.put(("yt_done", f"Saved to: {out_dir}"))
        except Exception as ex:
            self.log_queue_event("YouTube", url, "Failed", str(ex))
            self.ui_queue.put(("yt_error", str(ex)))
