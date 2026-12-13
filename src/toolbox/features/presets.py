"""Persisted compression and download defaults."""

import tkinter as tk
from tkinter import ttk

from toolbox.constants import COMPRESS_PRESETS, RESOLUTION_MAP
from toolbox.ui.theme import card, guide_panel


class PresetTools:
    """Persisted compression and download defaults."""

    def build_presets_page(self):
        self.compress_preset_var = tk.StringVar(
            value=self.get_config_value("compress_preset", "Balanced")
        )
        self.preset_yt_mode_var = tk.StringVar(
            value=self.get_config_value("yt_default_mode", "Video")
        )
        self.preset_yt_res_var = tk.StringVar(
            value=self.get_config_value("yt_default_resolution", "Best available")
        )
        guide_panel(
            self.presets_tab,
            "Set once. Reuse.",
            [
                ("Compression", "Choose the balance between quality, file size and speed."),
                ("Downloads", "Pick a default media type and resolution for YouTube."),
                ("Apply", "Save your choices before starting your next job."),
            ],
            "New defaults affect new jobs. Running jobs keep their current settings.",
        )
        self.presets_wrap = card(self.presets_tab, padding=22)
        self.presets_wrap.pack(fill="both", expand=True)
        ttk.Label(self.presets_wrap, text="Default Presets", font=("Segoe UI", 12, "bold")).pack(
            anchor="w", pady=(0, 10)
        )
        self.row1 = ttk.Frame(self.presets_wrap)
        self.row1.pack(fill="x", pady=(0, 8))
        ttk.Label(self.row1, text="Compression preset", width=20).pack(side="left")
        ttk.Combobox(
            self.row1,
            textvariable=self.compress_preset_var,
            values=list(COMPRESS_PRESETS.keys()),
            state="readonly",
            width=24,
        ).pack(side="left")
        self.row2 = ttk.Frame(self.presets_wrap)
        self.row2.pack(fill="x", pady=(0, 8))
        ttk.Label(self.row2, text="YouTube default mode", width=20).pack(side="left")
        ttk.Combobox(
            self.row2,
            textvariable=self.preset_yt_mode_var,
            values=["Video", "Audio"],
            state="readonly",
            width=24,
        ).pack(side="left")
        self.row3 = ttk.Frame(self.presets_wrap)
        self.row3.pack(fill="x", pady=(0, 12))
        ttk.Label(self.row3, text="YouTube default resolution", width=20).pack(side="left")
        ttk.Combobox(
            self.row3,
            textvariable=self.preset_yt_res_var,
            values=list(RESOLUTION_MAP.keys()),
            state="readonly",
            width=24,
        ).pack(side="left")
        ttk.Button(
            self.presets_wrap,
            text="Apply Presets",
            style="Accent.TButton",
            command=self.apply_presets,
        ).pack(anchor="w")
        ttk.Label(
            self.presets_wrap,
            text="Presets affect new jobs only. Running jobs keep their current settings.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(10, 0))

    def apply_presets(self):
        selected_compress = self.compress_preset_var.get().strip()
        selected_yt_mode = self.preset_yt_mode_var.get().strip()
        selected_yt_res = self.preset_yt_res_var.get().strip()
        if selected_compress in COMPRESS_PRESETS:
            self.set_config_value("compress_preset", selected_compress)
        if selected_yt_mode in ("Video", "Audio"):
            self.set_config_value("yt_default_mode", selected_yt_mode)
            self.yt_media_var.set(selected_yt_mode)
        if selected_yt_res in RESOLUTION_MAP:
            self.set_config_value("yt_default_resolution", selected_yt_res)
            self.yt_resolution_var.set(selected_yt_res)
            self.channel_resolution_var.set(selected_yt_res)
        self.set_config_value("extreme_target_enabled", bool(self.extreme_mode_var.get()))
        self.set_config_value("target_size_mb", self.target_size_mb_var.get().strip())
        self.set_global_status("Presets saved.", "#7CFC00")
