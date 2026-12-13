"""Configuration, executable discovery and shared file actions."""

import json
import os
import shutil
import subprocess
import threading
import tkinter as tk
import urllib.parse
import urllib.request
from pathlib import Path
from tkinter import filedialog, ttk

from toolbox.constants import PROJECT_ROOT
from toolbox.dependencies import PIL_AVAILABLE, PYMUPDF_AVAILABLE, YTDLP_AVAILABLE


class SystemTools:
    """Configuration, executable discovery and shared file actions."""

    def build_system_page(self):
        self.health_status_var = tk.StringVar(value="Idle")
        self.health_wrap = ttk.Frame(self.health_tab, padding=(14, 12))
        self.health_wrap.pack(fill="both", expand=True)
        self.health_top = ttk.Frame(self.health_wrap)
        self.health_top.pack(fill="x", pady=(0, 8))
        ttk.Label(self.health_top, text="System Health", font=("Segoe UI", 11, "bold")).pack(
            side="left"
        )
        self.health_run_btn = ttk.Button(
            self.health_top,
            text="Run Health Check",
            style="Accent.TButton",
            command=self.start_health_check,
        )
        self.health_run_btn.pack(side="right")
        ttk.Label(self.health_top, textvariable=self.health_status_var, style="Muted.TLabel").pack(
            side="right", padx=(0, 10)
        )
        self.health_tree = ttk.Treeview(
            self.health_wrap, columns=("check", "status", "details"), show="headings", height=16
        )
        self.health_tree.heading("check", text="Check")
        self.health_tree.heading("status", text="Status")
        self.health_tree.heading("details", text="Details")
        self.health_tree.column("check", width=220, anchor="w")
        self.health_tree.column("status", width=90, anchor="w")
        self.health_tree.column("details", width=510, anchor="w")
        self.health_scroll = ttk.Scrollbar(
            self.health_wrap, orient="vertical", command=self.health_tree.yview
        )
        self.health_tree.configure(yscrollcommand=self.health_scroll.set)
        self.health_scroll.pack(side="right", fill="y")
        self.health_tree.pack(side="left", fill="both", expand=True)

    def load_config(self):
        if not self.config_path.exists():
            return {}
        try:
            return json.loads(self.config_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_config(self, config):
        self.config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")

    def get_config_value(self, key, default=""):
        return self.load_config().get(key, default)

    def set_config_value(self, key, value):
        data = self.load_config()
        data[key] = value
        self.save_config(data)

    def set_global_status(self, msg, color="#c8c8c8"):
        self.status_label.config(text=msg, foreground=color)

    def resolve_ffmpeg(self):
        if self.ffmpeg_path and Path(self.ffmpeg_path).exists():
            return self.ffmpeg_path
        configured = self.get_config_value("ffmpeg_path", "")
        if configured and Path(configured).exists():
            self.ffmpeg_path = configured
            return self.ffmpeg_path
        local_ffmpeg = PROJECT_ROOT / "ffmpeg.exe"
        if local_ffmpeg.exists():
            self.ffmpeg_path = str(local_ffmpeg)
            return self.ffmpeg_path
        path_ffmpeg = shutil.which("ffmpeg")
        if path_ffmpeg:
            self.ffmpeg_path = path_ffmpeg
            return self.ffmpeg_path
        return ""

    def resolve_ffprobe(self, ffmpeg_executable):
        sibling = Path(ffmpeg_executable).with_name("ffprobe.exe")
        if sibling.exists():
            return str(sibling)
        return shutil.which("ffprobe") or ""

    def resolve_ghostscript(self):
        configured = self.get_config_value("ghostscript_path", "")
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

    def choose_ghostscript(self):
        selected = filedialog.askopenfilename(
            title="Select Ghostscript executable",
            filetypes=[("Ghostscript", "gswin64c.exe"), ("Executable", "*.exe")],
        )
        if selected:
            self.set_config_value("ghostscript_path", selected)
            self.set_global_status("Ghostscript path saved.", "#7CFC00")

    def choose_ffmpeg(self):
        selected = filedialog.askopenfilename(
            title="Select ffmpeg executable",
            filetypes=[("FFmpeg Executable", "ffmpeg.exe"), ("Executable", "*.exe")],
        )
        if selected:
            self.ffmpeg_path = selected
            self.set_config_value("ffmpeg_path", selected)
            self.set_global_status("FFmpeg path saved.", "#7CFC00")

    def choose_output_folder(self):
        selected = filedialog.askdirectory(title="Select output folder")
        if selected:
            self.output_dir_var.set(selected)
            self.set_config_value("output_dir", selected)
            self.set_global_status("Output folder saved.", "#7CFC00")

    def normalize_dropped_paths(self, raw_path):
        values = self.root.tk.splitlist(raw_path)
        cleaned = [v.strip("{}").strip() for v in values if v.strip()]
        return cleaned

    def unique_output_path(self, base_dir, stem):
        candidate = Path(base_dir) / f"{stem}_compressed.mp4"
        if not candidate.exists():
            return candidate
        idx = 1
        while True:
            candidate = Path(base_dir) / f"{stem}_compressed_{idx}.mp4"
            if not candidate.exists():
                return candidate
            idx += 1

    def format_bytes_human(self, size_bytes):
        value = float(size_bytes)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if value < 1024.0 or unit == "TB":
                return f"{value:.2f} {unit}"
            value /= 1024.0
        return f"{size_bytes} B"

    def open_output_file(self, tid):
        task = self.tasks.get(tid)
        if not task or not task.get("output"):
            return
        output_path = Path(task["output"])
        if output_path.exists():
            subprocess.run(["explorer", str(output_path)], check=False)

    def download_one(self, tid):
        task = self.tasks.get(tid)
        if not task or not task.get("output"):
            return
        src = Path(task["output"])
        if not src.exists():
            self.set_global_status("Output file missing.", "#ff8080")
            return
        try:
            subprocess.run(["explorer", "/select,", str(src)], check=False)
            self.set_global_status(f"Opened folder: {src.name}", "#7CFC00")
        except Exception as ex:
            self.set_global_status(f"Error: {ex}", "#ff8080")

    def download_all(self):
        completed = [t for t in self.tasks.values() if t.get("done") and t.get("output")]
        if not completed:
            self.set_global_status("No finished files to download.", "#ff8080")
            return
        dest_dir = (
            Path(self.output_dir_var.get().strip())
            if self.output_dir_var.get().strip()
            else Path.home() / "Desktop"
        )
        try:
            subprocess.run(["explorer", str(dest_dir)], check=False)
            self.set_global_status(f"Opened output folder ({len(completed)} file(s)).", "#7CFC00")
        except Exception as ex:
            self.set_global_status(f"Error: {ex}", "#ff8080")

    def is_output_writable(self, path_value):
        out_dir = Path(path_value.strip()) if path_value.strip() else Path.home() / "Desktop"
        out_dir.mkdir(parents=True, exist_ok=True)
        probe = out_dir / ".write_test.tmp"
        try:
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return (True, str(out_dir))
        except Exception as ex:
            return (False, f"{out_dir} ({ex})")

    def start_health_check(self):
        self.health_run_btn.config(state="disabled")
        self.health_status_var.set("Running checks...")
        threading.Thread(target=self.health_check_worker, daemon=True).start()

    def health_check_worker(self):
        checks = []
        ffmpeg_executable = self.resolve_ffmpeg()
        checks.append(("ffmpeg", bool(ffmpeg_executable), ffmpeg_executable or "Not found"))
        ffprobe_executable = self.resolve_ffprobe(ffmpeg_executable) if ffmpeg_executable else ""
        checks.append(("ffprobe", bool(ffprobe_executable), ffprobe_executable or "Not found"))
        checks.append(("yt-dlp", YTDLP_AVAILABLE, "Installed" if YTDLP_AVAILABLE else "Missing"))
        checks.append(("Pillow", PIL_AVAILABLE, "Installed" if PIL_AVAILABLE else "Missing"))
        checks.append(
            ("PyMuPDF", PYMUPDF_AVAILABLE, "Installed" if PYMUPDF_AVAILABLE else "Missing")
        )
        ok_write, write_details = self.is_output_writable(self.output_dir_var.get())
        checks.append(("Output folder write", ok_write, write_details))
        net_ok = False
        net_msg = "Unavailable"
        try:
            req = urllib.request.Request(
                "https://www.youtube.com", headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=8):
                net_ok = True
                net_msg = "Reachable"
        except Exception as ex:
            net_msg = str(ex)
        checks.append(("YouTube reachability", net_ok, net_msg))
        self.ui_queue.put(("health_result", checks))
