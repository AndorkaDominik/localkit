"""Job rows, worker events and queue history."""

import io
import queue
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import ttk

from toolbox.constants import CHANNEL_THUMBNAIL_SIZE, MAX_QUEUE_EVENTS
from toolbox.dependencies import PIL_AVAILABLE, Image, ImageOps, ImageTk


class JobTools:
    """Job rows, worker events and queue history."""

    def build_jobs_page(self):
        self.queue_summary_var = tk.StringVar(value="Events: 0")
        self.queue_wrap = ttk.Frame(self.queue_tab, padding=(14, 12))
        self.queue_wrap.pack(fill="both", expand=True)
        self.queue_top = ttk.Frame(self.queue_wrap)
        self.queue_top.pack(fill="x", pady=(0, 8))
        ttk.Label(self.queue_top, text="Recent Jobs", font=("Segoe UI", 11, "bold")).pack(
            side="left"
        )
        ttk.Label(self.queue_top, textvariable=self.queue_summary_var, style="Muted.TLabel").pack(
            side="left", padx=(10, 0)
        )
        ttk.Button(self.queue_top, text="Clear", command=self.clear_queue_events).pack(side="right")
        self.queue_tree = ttk.Treeview(
            self.queue_wrap,
            columns=("time", "source", "item", "status", "details"),
            show="headings",
            height=18,
        )
        self.queue_tree.heading("time", text="Time")
        self.queue_tree.heading("source", text="Source")
        self.queue_tree.heading("item", text="Item")
        self.queue_tree.heading("status", text="Status")
        self.queue_tree.heading("details", text="Details")
        self.queue_tree.column("time", width=80, anchor="w")
        self.queue_tree.column("source", width=100, anchor="w")
        self.queue_tree.column("item", width=220, anchor="w")
        self.queue_tree.column("status", width=90, anchor="w")
        self.queue_tree.column("details", width=330, anchor="w")
        self.queue_scroll = ttk.Scrollbar(
            self.queue_wrap, orient="vertical", command=self.queue_tree.yview
        )
        self.queue_tree.configure(yscrollcommand=self.queue_scroll.set)
        self.queue_scroll.pack(side="right", fill="y")
        self.queue_tree.pack(side="left", fill="both", expand=True)

    def add_task(self, input_path, media="video"):
        p = Path(input_path)
        if not p.exists():
            self.set_global_status(f"Missing file: {p.name}", "#ff8080")
            return
        if media == "video" and p.suffix.lower() != ".mp4":
            self.set_global_status(f"Skipped (not mp4): {p.name}", "#ff8080")
            return
        settings = None
        if media == "image":
            if not PIL_AVAILABLE:
                self.set_global_status("Install Pillow: py -m pip install Pillow", "#ff8080")
                return
            from toolbox.features.image_compression import IMAGE_EXTENSIONS

            if p.suffix.lower() not in IMAGE_EXTENSIONS or not p.is_file():
                self.set_global_status(f"Unsupported image: {p.name}", "#ff8080")
                return
            try:
                target = (
                    float(self.image_target_var.get().replace(",", "."))
                    if self.image_brutal_var.get()
                    else 0
                )
                import math

                if (
                    not math.isfinite(target)
                    or target < 0
                    or (self.image_brutal_var.get() and int(target * 1048576) < 1)
                ):
                    raise ValueError
            except ValueError:
                self.set_global_status("Enter a positive target size in MB.", "#ff8080")
                return
            settings = (
                self.image_preset_var.get(),
                int(target * 1048576),
                self.image_format_var.get(),
                self.output_dir_var.get().strip(),
                self.image_keep_name_var.get(),
            )
        self.task_counter += 1
        tid = self.task_counter
        task_canvas = self.image_canvas if media == "image" else self.canvas
        task_canvas.empty_label.place_forget()
        row = ttk.Frame(
            self.image_tasks_container if media == "image" else self.tasks_container, padding=(8, 6)
        )
        row.pack(fill="x", padx=8, pady=4)
        name_lbl = ttk.Label(row, text=p.name)
        name_lbl.grid(row=0, column=0, sticky="w")
        status_lbl = ttk.Label(row, text="Queued", foreground="#aaaaaa")
        status_lbl.grid(row=0, column=1, sticky="e", padx=(8, 0))
        bar = ttk.Progressbar(row, maximum=100, value=0, length=320)
        bar.grid(row=1, column=0, columnspan=2, sticky="we", pady=(6, 4))
        btn_frame = ttk.Frame(row)
        btn_frame.grid(row=2, column=0, columnspan=2, sticky="e")
        download_btn = ttk.Button(
            btn_frame,
            text="Download",
            state="disabled",
            command=lambda _tid=tid: self.download_one(_tid),
        )
        download_btn.pack(side="right", padx=(4, 0))
        open_btn = ttk.Button(
            btn_frame,
            text="Open",
            state="disabled",
            command=lambda _tid=tid: self.open_output_file(_tid),
        )
        open_btn.pack(side="right")
        row.columnconfigure(0, weight=1)
        self.tasks[tid] = {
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
            threading.Thread(target=self.image_worker, args=(tid,), daemon=True).start()
        else:
            self.start_compression(tid)

    def process_ui_queue(self):
        try:
            while True:
                item = self.ui_queue.get_nowait()
                event = item[0]
                if event == "yt_progress":
                    self.yt_progress["value"] = float(item[1])
                    continue
                if event == "yt_status":
                    self.yt_status_var.set(item[1])
                    continue
                if event == "yt_done":
                    self.yt_download_running = False
                    self.yt_download_btn.config(state="normal")
                    self.yt_status_var.set("Done")
                    self.set_global_status(item[1], "#7CFC00")
                    continue
                if event == "yt_error":
                    self.yt_download_running = False
                    self.yt_download_btn.config(state="normal")
                    self.yt_status_var.set("Failed")
                    self.yt_progress["value"] = 0
                    self.set_global_status(f"YouTube error: {item[1]}", "#ff8080")
                    continue
                if event == "pdf_progress":
                    self.pdf_progress["value"] = float(item[1])
                    continue
                if event == "pdf_done":
                    result = item[1]
                    self.pdf_compress_btn.config(state="normal")
                    self.pdf_progress["value"] = 100
                    output_path = result["output"]
                    target_label = self.format_bytes_human(result["target_bytes"])
                    result_label = self.format_bytes_human(result["best_size"])
                    if result["met_target"]:
                        self.pdf_status_var.set(f"Done: {result_label} (target <= {target_label})")
                        self.set_global_status(f"PDF compressed: {output_path.name}", "#7CFC00")
                    else:
                        self.pdf_status_var.set(
                            f"Best effort: {result_label}; target {target_label} not reached"
                        )
                        self.set_global_status(
                            "PDF compressed, but target size was not reached.", "#ffcc66"
                        )
                    continue
                if event == "pdf_error":
                    self.pdf_compress_btn.config(state="normal")
                    self.pdf_progress["value"] = 0
                    self.pdf_status_var.set(f"Failed: {item[1]}")
                    self.set_global_status(f"PDF error: {item[1]}", "#ff8080")
                    continue
                if event == "ch_status":
                    self.channel_status_var.set(item[1])
                    continue
                if event == "ch_playlists_loaded":
                    self.channel_fetch_running = False
                    self.channel_load_btn.config(state="normal")
                    self.channel_playlists = item[1]
                    self.channel_playlist_listbox.delete(0, tk.END)
                    self.clear_channel_video_rows()
                    self.channel_videos = []
                    for pl in self.channel_playlists:
                        self.channel_playlist_listbox.insert(tk.END, pl["title"])
                    if self.channel_playlists:
                        self.channel_playlist_listbox.selection_clear(0, tk.END)
                        self.channel_playlist_listbox.selection_set(0)
                        self.channel_playlist_listbox.activate(0)
                        self.channel_playlist_listbox.see(0)
                        self.channel_status_var.set(
                            f"Loaded {len(self.channel_playlists)} playlist(s). Opening first playlist..."
                        )
                        self.set_global_status("Channel playlists loaded.", "#7CFC00")
                        self.start_channel_load_videos_for_selected()
                    else:
                        self.channel_status_var.set("No public playlists found.")
                        self.set_global_status("No public playlists found.", "#ffcc66")
                    continue
                if event == "ch_videos_loaded":
                    playlist_title = item[1]
                    self.channel_videos = item[2]
                    self.populate_channel_video_rows(self.channel_videos)
                    self.channel_status_var.set(
                        f"{playlist_title}: {len(self.channel_videos)} video(s)"
                    )
                    self.set_global_status("Playlist loaded.", "#7CFC00")
                    continue
                if event == "ch_thumb_loaded":
                    video_index = item[1]
                    raw = item[2]
                    lbl = self.channel_thumb_labels.get(video_index)
                    if lbl and PIL_AVAILABLE:
                        try:
                            img = Image.open(io.BytesIO(raw)).convert("RGB")
                            resample = (
                                Image.Resampling.LANCZOS
                                if hasattr(Image, "Resampling")
                                else Image.LANCZOS
                            )
                            img = ImageOps.fit(img, CHANNEL_THUMBNAIL_SIZE, method=resample)
                            photo = ImageTk.PhotoImage(img)
                            lbl.config(image=photo, text="")
                            self.channel_thumb_images[video_index] = photo
                        except Exception:
                            pass
                    continue
                if event == "ch_item_done":
                    self.channel_status_var.set(item[1])
                    self.set_global_status(item[1], "#7CFC00")
                    continue
                if event == "ch_batch_done":
                    self.channel_batch_running = False
                    self.channel_bulk_mode_combo.config(state="readonly")
                    self.channel_bulk_run_btn.config(state="normal")
                    ok_count, fail_count = (item[1], item[2])
                    self.channel_status_var.set(
                        f"Whole playlist finished. OK: {ok_count}, Failed: {fail_count}"
                    )
                    self.set_global_status(
                        f"Whole playlist finished. OK: {ok_count}, Failed: {fail_count}", "#7CFC00"
                    )
                    continue
                if event == "ch_error":
                    if self.channel_fetch_running:
                        self.channel_fetch_running = False
                        self.channel_load_btn.config(state="normal")
                    self.channel_status_var.set("Failed")
                    self.set_global_status(f"Channel error: {item[1]}", "#ff8080")
                    continue
                if event == "health_result":
                    self.health_tree.delete(*self.health_tree.get_children())
                    ok_count = 0
                    for name, ok, details in item[1]:
                        status = "OK" if ok else "Issue"
                        self.health_tree.insert(
                            "", "end", values=(name, status, details), tags=(status,)
                        )
                        if ok:
                            ok_count += 1
                    self.health_tree.tag_configure("OK", foreground="#9AE6B4")
                    self.health_tree.tag_configure("Issue", foreground="#FCA5A5")
                    self.health_run_btn.config(state="normal")
                    self.health_status_var.set(f"Health check done: {ok_count}/{len(item[1])} OK")
                    continue
                tid = item[1]
                task = self.tasks.get(tid)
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
                        self.set_global_status(note, "#ffcc66")
                    else:
                        self.set_global_status("Finished one file.", "#7CFC00")
                elif event == "error":
                    msg = item[2]
                    task["error"] = msg
                    task["status"].config(text="Failed", foreground="#ff8080")
                    self.set_global_status(f"Error: {msg}", "#ff8080")
        except queue.Empty:
            pass
        self.root.after(120, self.process_ui_queue)

    def log_queue_event(self, source, item, status, details=""):
        self.queue_event_log.append(
            {
                "time": datetime.now().strftime("%H:%M:%S"),
                "source": source,
                "item": item,
                "status": status,
                "details": details,
            }
        )
        if len(self.queue_event_log) > MAX_QUEUE_EVENTS:
            del self.queue_event_log[0 : len(self.queue_event_log) - MAX_QUEUE_EVENTS]

    def clear_queue_events(self):
        self.queue_event_log.clear()
        self.refresh_queue_manager_view()

    def refresh_queue_manager_view(self):
        if not hasattr(self, "queue_tree"):
            return
        self.queue_tree.delete(*self.queue_tree.get_children())
        recent = self.queue_event_log[-300:]
        for event in recent:
            self.queue_tree.insert(
                "",
                "end",
                values=(
                    event["time"],
                    event["source"],
                    event["item"],
                    event["status"],
                    event["details"],
                ),
            )
        self.queue_summary_var.set(f"Events: {len(self.queue_event_log)}")
        self.root.after(800, self.refresh_queue_manager_view)
