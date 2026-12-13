"""Application shell and shared scrolling behavior."""

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from toolbox.dependencies import DND_AVAILABLE, DND_FILES
from toolbox.features.pdf_organizer import PDFOrganizer
from toolbox.ui.theme import ToolboxShell


class WorkspaceLayout:
    """Application shell and shared scrolling behavior."""

    def build_shell_page(self):
        self.output_default = self.get_config_value("output_dir", str(Path.home() / "Desktop"))
        self.output_dir_var = tk.StringVar(value=self.output_default)
        self.extreme_mode_var = tk.BooleanVar(
            value=bool(self.get_config_value("extreme_target_enabled", False))
        )
        self.target_size_mb_var = tk.StringVar(
            value=str(self.get_config_value("target_size_mb", "8"))
        )
        self.shell = ToolboxShell(
            self.root, self.output_dir_var, self.choose_output_folder, self.choose_ffmpeg
        )
        self.notebook = self.shell.host
        self.compressor_tab = ttk.Frame(self.notebook, style="Workspace.TFrame")
        self.image_tab = ttk.Frame(self.notebook, style="Workspace.TFrame")
        self.pdf_tab = ttk.Frame(self.notebook, style="Workspace.TFrame")
        self.pdf_organizer_tab = PDFOrganizer(
            self.notebook, lambda: self.output_dir_var.get(), DND_FILES if DND_AVAILABLE else None
        )
        self.youtube_tab = ttk.Frame(self.notebook, style="Workspace.TFrame")
        self.channel_tab = ttk.Frame(self.notebook, style="Workspace.TFrame")
        self.queue_tab = ttk.Frame(self.notebook, style="Workspace.TFrame")
        self.presets_tab = ttk.Frame(self.notebook, style="Workspace.TFrame")
        self.health_tab = ttk.Frame(self.notebook, style="Workspace.TFrame")
        self.shell.group("File tools")
        self.shell.add(
            self.compressor_tab,
            "Video compressor",
            "Smaller MP4 files. The same possibilities.",
            "▷",
        )
        self.shell.add(
            self.image_tab,
            "Image compressor",
            "Optimize your images, one file or a whole batch at a time.",
            "▧",
        )
        self.shell.add(
            self.pdf_tab,
            "PDF compressor",
            "Reduce document size with a target that works for you.",
            "▤",
        )
        self.shell.add(
            self.pdf_organizer_tab,
            "PDF organizer",
            "Merge, reorder and remove pages in a visual workspace.",
            "▦",
        )
        self.shell.group("Downloads")
        self.shell.add(
            self.youtube_tab,
            "YouTube downloader",
            "Save video or audio with your preferred quality.",
            "↓",
        )
        self.shell.add(
            self.channel_tab,
            "Channel playlists",
            "Browse public playlists and download the videos you need.",
            "≡",
        )
        self.shell.group("Manage")
        self.shell.add(
            self.queue_tab,
            "Queue manager",
            "Your recent jobs and their progress, all in one place.",
            "≣",
        )
        self.shell.add(
            self.presets_tab,
            "Presets",
            "Your preferred defaults for new compression and download jobs.",
            "⚙",
        )
        self.shell.add(
            self.health_tab,
            "Health check",
            "Check the tools and dependencies behind your workspace.",
            "⊙",
        )

    def bind_mousewheel_to_canvas(self, canvas_widget, active_area_widget):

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
