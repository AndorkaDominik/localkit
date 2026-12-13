"""Channel playlists, thumbnails and bulk downloads."""

import threading
import tkinter as tk
import urllib.parse
import urllib.request
from pathlib import Path
from tkinter import ttk

from toolbox.constants import (
    ACCENT_DARK,
    CHANNEL_BULK_MODE_MAP,
    CHANNEL_THUMBNAIL_SIZE,
    RESOLUTION_MAP,
)
from toolbox.dependencies import PIL_AVAILABLE, YTDLP_AVAILABLE, yt_dlp
from toolbox.ui.theme import INPUT as BG_INPUT
from toolbox.ui.theme import MUTED as FG_MUTED
from toolbox.ui.theme import SURFACE as BG_SURFACE
from toolbox.ui.theme import TEXT as FG_MAIN


class PlaylistTools:
    """Channel playlists, thumbnails and bulk downloads."""

    def build_playlists_page(self):
        self.channel_url_var = tk.StringVar(value="https://www.youtube.com/@dominikandorka")
        self.channel_status_var = tk.StringVar(value="Idle")
        self.channel_resolution_var = tk.StringVar(
            value=self.get_config_value("yt_default_resolution", "Best available")
        )
        self.channel_bulk_mode_var = tk.StringVar(value="Video (MP4)")
        self.channel_main = ttk.Frame(self.channel_tab, padding=(12, 10))
        self.channel_main.pack(fill="both", expand=True)
        self.channel_top = ttk.Frame(self.channel_main)
        self.channel_top.pack(fill="x", pady=(0, 8))
        ttk.Label(
            self.channel_top,
            text="Channel URL (@name, /channel/, /c/)",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w")
        self.channel_url_entry = ttk.Entry(self.channel_top, textvariable=self.channel_url_var)
        self.channel_url_entry.pack(fill="x", pady=(4, 6))
        self.channel_controls = ttk.Frame(self.channel_top)
        self.channel_controls.pack(fill="x")
        self.channel_load_btn = ttk.Button(
            self.channel_controls,
            text="Fetch Public Playlists",
            command=self.start_channel_fetch_playlists,
            style="Accent.TButton",
        )
        self.channel_load_btn.pack(side="left", padx=(0, 8))
        ttk.Label(self.channel_controls, text="Resolution").pack(side="left", padx=(6, 6))
        self.channel_res_combo = ttk.Combobox(
            self.channel_controls,
            textvariable=self.channel_resolution_var,
            values=list(RESOLUTION_MAP.keys()),
            state="readonly",
            width=18,
        )
        self.channel_res_combo.pack(side="left")
        self.channel_bulk_controls = ttk.Frame(self.channel_top)
        self.channel_bulk_controls.pack(fill="x", pady=(8, 0))
        ttk.Label(
            self.channel_bulk_controls, text="Whole Playlist", font=("Segoe UI", 9, "bold")
        ).pack(side="left", padx=(0, 8))
        self.channel_bulk_mode_combo = ttk.Combobox(
            self.channel_bulk_controls,
            textvariable=self.channel_bulk_mode_var,
            values=list(CHANNEL_BULK_MODE_MAP.keys()),
            state="readonly",
            width=20,
        )
        self.channel_bulk_mode_combo.pack(side="left", padx=(0, 8))
        self.channel_bulk_run_btn = ttk.Button(
            self.channel_bulk_controls,
            text="Run",
            command=self.start_channel_bulk_action,
            style="Accent.TButton",
        )
        self.channel_bulk_run_btn.pack(side="left", padx=(0, 10))
        ttk.Label(
            self.channel_bulk_controls,
            text="Select playlist first, then run action",
            foreground=FG_MUTED,
        ).pack(side="left")
        self.channel_split = ttk.Frame(self.channel_main)
        self.channel_split.pack(fill="both", expand=True)
        self.left_panel = ttk.Frame(self.channel_split)
        self.left_panel.pack(side="left", fill="y", padx=(0, 10))
        ttk.Label(self.left_panel, text="Playlists", font=("Segoe UI", 10, "bold")).pack(
            anchor="w", pady=(0, 4)
        )
        self.channel_playlist_listbox = tk.Listbox(
            self.left_panel,
            width=25,
            height=12,
            bg=BG_INPUT,
            fg=FG_MAIN,
            selectbackground=ACCENT_DARK,
            selectforeground="#ffffff",
            activestyle="none",
            relief="solid",
            bd=1,
        )
        self.channel_playlist_listbox.pack(side="left", fill="y")
        self.channel_playlist_scroll = ttk.Scrollbar(
            self.left_panel, orient="vertical", command=self.channel_playlist_listbox.yview
        )
        self.channel_playlist_scroll.pack(side="right", fill="y")
        self.channel_playlist_listbox.configure(yscrollcommand=self.channel_playlist_scroll.set)
        self.channel_playlist_listbox.bind(
            "<<ListboxSelect>>", self.start_channel_load_videos_for_selected
        )
        self.right_panel = ttk.Frame(self.channel_split)
        self.right_panel.pack(side="left", fill="both", expand=True)
        ttk.Label(
            self.right_panel, text="Videos In Selected Playlist", font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", pady=(0, 4))
        self.channel_video_canvas = tk.Canvas(self.right_panel, bg=BG_SURFACE, highlightthickness=0)
        self.channel_video_scroll = ttk.Scrollbar(
            self.right_panel, orient="vertical", command=self.channel_video_canvas.yview
        )
        self.channel_video_canvas.configure(yscrollcommand=self.channel_video_scroll.set)
        self.channel_video_scroll.pack(side="right", fill="y")
        self.channel_video_canvas.pack(side="left", fill="both", expand=True)
        self.channel_video_rows_wrap = ttk.Frame(self.channel_video_canvas)
        self.channel_video_window = self.channel_video_canvas.create_window(
            (0, 0), window=self.channel_video_rows_wrap, anchor="nw"
        )
        self.channel_video_rows_wrap.bind("<Configure>", self.on_channel_rows_configure)
        self.channel_video_canvas.bind("<Configure>", self.on_channel_canvas_configure)
        self.bind_mousewheel_to_canvas(self.channel_video_canvas, self.right_panel)
        ttk.Label(
            self.channel_main, textvariable=self.channel_status_var, foreground=FG_MUTED
        ).pack(side="bottom", anchor="w", pady=(8, 0), before=self.channel_split)

    def normalize_channel_playlists_url(self, url):
        raw = (url or "").strip()
        if not raw:
            return raw
        if "youtube.com/@" in raw and "/playlists" not in raw:
            return raw.rstrip("/") + "/playlists"
        return raw

    def choose_thumbnail_url(self, entry, video_url, video_id):
        thumbs = entry.get("thumbnails") or []
        if thumbs:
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

    def fetch_thumbnail_bytes(self, url):
        if not url:
            return None
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.read()

    def thumbnail_worker(self, video_index, video_id, thumb_url):
        candidates = []
        if video_id:
            candidates.extend(
                [
                    f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg",
                    f"https://i.ytimg.com/vi/{video_id}/sddefault.jpg",
                    f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
                    f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
                ]
            )
        if thumb_url:
            candidates.append(thumb_url)
        try:
            for candidate in candidates:
                try:
                    data = self.fetch_thumbnail_bytes(candidate)
                    if data and len(data) > 1024:
                        self.ui_queue.put(("ch_thumb_loaded", video_index, data))
                        return
                except Exception:
                    continue
        except Exception:
            pass

    def run_channel_video_download(self, video_url, video_title, compressed):
        out_dir = (
            Path(self.output_dir_var.get().strip())
            if self.output_dir_var.get().strip()
            else Path.home() / "Desktop"
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        ffmpeg_executable = self.resolve_ffmpeg()
        has_ffmpeg = bool(ffmpeg_executable)
        cap = RESOLUTION_MAP.get(self.channel_resolution_var.get().strip() or "Best available")
        opts = self.build_video_ydl_options(out_dir, cap, has_ffmpeg, ffmpeg_executable)
        opts["noplaylist"] = True
        self.log_queue_event(
            "Channel", video_title, "Started", "Compressed" if compressed else "Download"
        )
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(video_url, download=True)
        downloaded = self.find_downloaded_path(info)
        if compressed:
            if not downloaded:
                raise RuntimeError("Could not find downloaded file to compress.")
            compressed_path = self.compress_existing_video(downloaded)
            try:
                downloaded.unlink(missing_ok=True)
            except Exception:
                pass
            self.log_queue_event("Channel", video_title, "Done", str(compressed_path))
            return (f"Compressed done: {video_title}", str(compressed_path))
        final_path = str(downloaded) if downloaded else str(out_dir)
        self.log_queue_event("Channel", video_title, "Done", final_path)
        return (f"Download done: {video_title}", final_path)

    def run_channel_audio_download(self, video_url, video_title, compressed):
        out_dir = (
            Path(self.output_dir_var.get().strip())
            if self.output_dir_var.get().strip()
            else Path.home() / "Desktop"
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        ffmpeg_executable = self.resolve_ffmpeg()
        if not ffmpeg_executable:
            raise RuntimeError("MP3 conversion requires ffmpeg.exe. Click 'Set FFmpeg EXE'.")
        quality = "96" if compressed else "192"
        opts = {
            "outtmpl": str(out_dir / "%(title).180B [%(id)s].%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "format": "bestaudio/best",
            "ffmpeg_location": ffmpeg_executable,
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": quality}
            ],
        }
        self.log_queue_event(
            "Channel", video_title, "Started", "MP3 compressed" if compressed else "MP3"
        )
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(video_url, download=True)
        downloaded = self.find_downloaded_path(info)
        label = "MP3 compressed done" if compressed else "MP3 done"
        final_path = str(downloaded) if downloaded else str(out_dir)
        self.log_queue_event("Channel", video_title, "Done", final_path)
        return (f"{label}: {video_title}", final_path)

    def run_channel_download_by_mode(self, video_url, video_title, mode):
        if mode == "video":
            return self.run_channel_video_download(video_url, video_title, compressed=False)
        if mode == "video_compressed":
            return self.run_channel_video_download(video_url, video_title, compressed=True)
        if mode == "mp3":
            return self.run_channel_audio_download(video_url, video_title, compressed=False)
        if mode == "mp3_compressed":
            return self.run_channel_audio_download(video_url, video_title, compressed=True)
        raise RuntimeError(f"Unknown mode: {mode}")

    def start_channel_fetch_playlists(self):
        if self.channel_fetch_running:
            self.set_global_status("Channel query already running.", "#ffcc66")
            return
        if not YTDLP_AVAILABLE:
            self.set_global_status("Missing dependency: pip install yt-dlp", "#ff8080")
            return
        url = self.channel_url_var.get().strip()
        if not url:
            self.set_global_status("Paste a channel URL first.", "#ff8080")
            return
        self.channel_fetch_running = True
        self.channel_load_btn.config(state="disabled")
        self.channel_status_var.set("Loading playlists...")
        thread = threading.Thread(
            target=self.channel_fetch_playlists_worker, args=(url,), daemon=True
        )
        thread.start()

    def channel_fetch_playlists_worker(self, channel_url):
        url = self.normalize_channel_playlists_url(channel_url)
        try:
            ydl_opts = {"quiet": True, "skip_download": True, "extract_flat": True}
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
            self.ui_queue.put(("ch_playlists_loaded", playlists))
        except Exception as ex:
            self.ui_queue.put(("ch_error", str(ex)))

    def start_channel_load_videos_for_selected(self, event=None):
        _ = event
        if not self.channel_playlists:
            return
        selected = self.channel_playlist_listbox.curselection()
        if not selected:
            return
        idx = selected[0]
        if idx < 0 or idx >= len(self.channel_playlists):
            return
        playlist = self.channel_playlists[idx]
        self.channel_status_var.set(f"Loading playlist: {playlist['title']}")
        t = threading.Thread(
            target=self.channel_fetch_playlist_videos_worker, args=(playlist,), daemon=True
        )
        t.start()

    def channel_fetch_playlist_videos_worker(self, playlist):
        try:
            ydl_opts = {"quiet": True, "skip_download": True, "extract_flat": True}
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
                thumb = self.choose_thumbnail_url(entry, vurl, vid)
                videos.append({"id": vid, "title": title, "url": vurl, "thumbnail": thumb})
            self.ui_queue.put(("ch_videos_loaded", playlist["title"], videos))
        except Exception as ex:
            self.ui_queue.put(("ch_error", str(ex)))

    def start_channel_video_download(self, video_url, video_title, compressed=False):
        if not YTDLP_AVAILABLE:
            self.set_global_status("Missing dependency: pip install yt-dlp", "#ff8080")
            return
        mode = "compressed" if compressed else "normal"
        self.channel_status_var.set(f"Downloading: {video_title} ({mode})")
        t = threading.Thread(
            target=self.channel_video_download_worker,
            args=(video_url, video_title, compressed),
            daemon=True,
        )
        t.start()

    def start_channel_whole_playlist_download(self, mode="video"):
        if self.channel_batch_running:
            self.set_global_status("Whole playlist download already running.", "#ffcc66")
            return
        if not self.channel_videos:
            self.set_global_status("Load a playlist first.", "#ff8080")
            return
        self.channel_status_var.set(f"Starting whole playlist ({mode})...")
        self.channel_batch_running = True
        self.channel_bulk_mode_combo.config(state="disabled")
        self.channel_bulk_run_btn.config(state="disabled")
        videos_copy = list(self.channel_videos)
        t = threading.Thread(
            target=self.channel_whole_playlist_download_worker,
            args=(videos_copy, mode),
            daemon=True,
        )
        t.start()

    def start_channel_bulk_action(self):
        selected = self.channel_bulk_mode_var.get().strip()
        mode = CHANNEL_BULK_MODE_MAP.get(selected, "video")
        self.start_channel_whole_playlist_download(mode=mode)

    def channel_whole_playlist_download_worker(self, videos, mode):
        ok_count = 0
        fail_count = 0
        try:
            for index, video in enumerate(videos, start=1):
                title = video.get("title", "Untitled video")
                url = video.get("url", "")
                if not url:
                    fail_count += 1
                    continue
                self.ui_queue.put(("ch_status", f"{index}/{len(videos)}: {title} ({mode})"))
                try:
                    msg, path = self.run_channel_download_by_mode(url, title, mode)
                    self.ui_queue.put(("ch_item_done", msg, path))
                    ok_count += 1
                except Exception as ex:
                    self.ui_queue.put(("ch_error", f"{title}: {ex}"))
                    fail_count += 1
        finally:
            self.ui_queue.put(("ch_batch_done", ok_count, fail_count))

    def channel_video_download_worker(self, video_url, video_title, compressed):
        try:
            msg, path = self.run_channel_video_download(video_url, video_title, compressed)
            self.ui_queue.put(("ch_item_done", msg, path))
        except Exception as ex:
            self.log_queue_event("Channel", video_title, "Failed", str(ex))
            self.ui_queue.put(("ch_error", str(ex)))

    def on_channel_rows_configure(self, _):
        self.channel_video_canvas.configure(scrollregion=self.channel_video_canvas.bbox("all"))

    def on_channel_canvas_configure(self, event):
        self.channel_video_canvas.itemconfig(self.channel_video_window, width=event.width)

    def clear_channel_video_rows(self):
        self.channel_thumb_labels.clear()
        self.channel_thumb_images.clear()
        for widget in self.channel_video_rows_wrap.winfo_children():
            widget.destroy()

    def populate_channel_video_rows(self, videos):
        self.clear_channel_video_rows()
        if not videos:
            ttk.Label(
                self.channel_video_rows_wrap,
                text="No videos found in this playlist.",
                foreground=FG_MUTED,
            ).pack(anchor="w", padx=6, pady=6)
            return
        for idx, video in enumerate(videos):
            vid = video.get("id", "")
            title = video.get("title", "Untitled video")
            url = video.get("url", "")
            thumb = video.get("thumbnail", "")
            row = ttk.Frame(self.channel_video_rows_wrap, padding=(6, 6))
            row.pack(fill="x", padx=4, pady=3)
            row.columnconfigure(1, weight=1)
            thumb_wrap = tk.Frame(
                row,
                width=CHANNEL_THUMBNAIL_SIZE[0],
                height=CHANNEL_THUMBNAIL_SIZE[1],
                bg=BG_INPUT,
                highlightthickness=1,
                highlightbackground="#293448",
            )
            thumb_wrap.grid(row=0, column=0, rowspan=2, sticky="nw", padx=(0, 8))
            thumb_wrap.grid_propagate(False)
            thumb_label = tk.Label(
                thumb_wrap, text="thumb", bg=BG_INPUT, fg="#bdbdbd", anchor="center"
            )
            thumb_label.pack(fill="both", expand=True)
            self.channel_thumb_labels[idx] = thumb_label
            ttk.Label(row, text=title, wraplength=320).grid(row=0, column=1, sticky="w")
            btns = ttk.Frame(row)
            btns.grid(row=1, column=1, sticky="w", pady=(4, 0))
            ttk.Button(
                btns,
                text="Download",
                style="Accent.TButton",
                command=lambda _u=url, _t=title: self.start_channel_video_download(
                    _u, _t, compressed=False
                ),
            ).pack(side="left", padx=(0, 6))
            ttk.Button(
                btns,
                text="Compressed",
                command=lambda _u=url, _t=title: self.start_channel_video_download(
                    _u, _t, compressed=True
                ),
            ).pack(side="left")
            if PIL_AVAILABLE:
                threading.Thread(
                    target=self.thumbnail_worker, args=(idx, vid, thumb), daemon=True
                ).start()
