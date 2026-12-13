"""Image file selection and compression jobs."""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from toolbox.dependencies import DND_AVAILABLE, DND_FILES
from toolbox.ui.theme import SURFACE as BG_SURFACE
from toolbox.ui.theme import card, drop_area, empty_state, section


class ImageTools:
    """Image file selection and compression jobs."""

    def build_images_page(self):
        self.image_preset_var = tk.StringVar(value="Balanced")
        self.image_format_var = tk.StringVar(value="Keep original")
        self.image_brutal_var = tk.BooleanVar(value=False)
        self.image_keep_name_var = tk.BooleanVar(value=False)
        self.image_target_var = tk.StringVar(value="1")
        self.image_settings = card(self.image_tab)
        self.image_settings.pack(side="right", fill="y", padx=(14, 0))
        self.image_settings.configure(width=250)
        self.image_settings.pack_propagate(False)
        section(self.image_settings, "Image settings", "Applied to new images.")
        for label, variable, values in (
            ("Preset", self.image_preset_var, ["Quality", "Balanced", "Small Size", "Fast"]),
            ("Output format", self.image_format_var, ["Keep original", "JPEG", "PNG", "WebP"]),
        ):
            ttk.Label(self.image_settings, text=label, style="Muted.TLabel").pack(
                anchor="w", pady=(0, 6)
            )
            ttk.Combobox(
                self.image_settings,
                textvariable=variable,
                values=values,
                state="readonly",
                width=18,
            ).pack(fill="x", pady=(0, 8))
        ttk.Separator(self.image_settings).pack(fill="x", pady=(4, 10))
        ttk.Checkbutton(
            self.image_settings, text="Brutal target mode", variable=self.image_brutal_var
        ).pack(anchor="w")
        ttk.Label(self.image_settings, text="Target size (MB)", style="Muted.TLabel").pack(
            anchor="w", pady=(6, 6)
        )
        ttk.Entry(self.image_settings, textvariable=self.image_target_var).pack(fill="x")
        ttk.Checkbutton(
            self.image_settings, text="Keep original filename", variable=self.image_keep_name_var
        ).pack(anchor="w", pady=(10, 4))
        ttk.Label(
            self.image_settings,
            text="JPG, PNG, WebP, BMP, TIFF, static GIF. BMP/TIFF/GIF output: PNG. JPEG transparency: white.",
            style="Muted.TLabel",
            font=("Segoe UI", 9),
            wraplength=208,
            justify="left",
        ).pack(anchor="w", pady=(8, 0))
        self.image_work = card(self.image_tab)
        self.image_work.pack(side="left", fill="both", expand=True)
        self.image_top = ttk.Frame(self.image_work)
        self.image_top.pack(fill="x", pady=(0, 16))
        ttk.Button(
            self.image_top,
            text="+  Add image files",
            command=self.choose_images,
            style="Accent.TButton",
        ).pack(side="left", padx=(0, 6))
        ttk.Button(self.image_top, text="Download All", command=self.download_all).pack(side="left")
        self.image_drop = drop_area(
            self.image_work, "Drop images here or click to browse", self.choose_images
        )
        self.image_drop.pack(fill="x", pady=(0, 18))
        if DND_AVAILABLE:
            self.image_drop.drop_target_register(DND_FILES)
            self.image_drop.dnd_bind("<<Drop>>", self.on_image_drop)
        else:
            self.image_drop.config(text="+   Click to add image files")
        section(self.image_work, "Files & progress")
        self.image_list = ttk.Frame(self.image_work)
        self.image_list.pack(fill="both", expand=True)
        self.image_canvas = tk.Canvas(self.image_list, bg=BG_SURFACE, highlightthickness=0)
        self.image_scroll = ttk.Scrollbar(
            self.image_list, orient="vertical", command=self.image_canvas.yview
        )
        self.image_canvas.configure(yscrollcommand=self.image_scroll.set)
        self.image_scroll.pack(side="right", fill="y")
        self.image_canvas.pack(side="left", fill="both", expand=True)
        empty_state(
            self.image_canvas,
            "Good images. Smaller files.",
            "Add images above to start your first batch.\nYour originals are kept unchanged.",
        )
        self.image_tasks_container = ttk.Frame(self.image_canvas)
        self.image_window = self.image_canvas.create_window(
            (0, 0), window=self.image_tasks_container, anchor="nw"
        )
        self.image_tasks_container.bind(
            "<Configure>",
            lambda _: self.image_canvas.configure(scrollregion=self.image_canvas.bbox("all")),
        )
        self.image_canvas.bind(
            "<Configure>",
            lambda event: self.image_canvas.itemconfig(self.image_window, width=event.width),
        )
        self.bind_mousewheel_to_canvas(self.image_canvas, self.image_list)

    def choose_images(self):
        selected = filedialog.askopenfilenames(
            title="Select images",
            filetypes=[("Images", "*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.gif")],
        )
        for path in selected:
            self.add_task(path, "image")

    def on_image_drop(self, event):
        for path in self.normalize_dropped_paths(event.data):
            self.add_task(path, "image")

    def image_worker(self, tid):
        task = self.tasks[tid]
        try:
            from toolbox.features.image_compression import compress_image

            preset, target, fmt, folder, keep_name = task["settings"]
            source = task["input"]
            suffix = (
                source.suffix.lower()
                if fmt == "Keep original"
                else {"JPEG": ".jpg", "PNG": ".png", "WebP": ".webp"}[fmt]
            )
            if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
                suffix = ".png"
            directory = Path(folder) if folder else Path.home() / "Desktop"
            directory.mkdir(parents=True, exist_ok=True)
            self.log_queue_event("Image Compressor", source.name, "Started", preset)
            self.ui_queue.put(("start", tid, "Compressing"))
            index = 0
            while True:
                ending = f"_{index}" if index else ""
                stem = source.stem if keep_name else f"{source.stem}_compressed"
                output = directory / f"{stem}{ending}{suffix}"
                try:
                    result = compress_image(
                        source,
                        output,
                        preset,
                        target,
                        progress_callback=lambda pct: self.ui_queue.put(("progress", tid, pct)),
                        status_callback=lambda msg: self.ui_queue.put(("status", tid, msg)),
                    )
                    break
                except FileExistsError:
                    index += 1
            note = f"Image: {self.format_bytes_human(source.stat().st_size)} -> {self.format_bytes_human(result['best_size'])}"
            if target:
                note += (
                    " | Target reached"
                    if result["met_target"]
                    else " | Best effort: target not reached"
                )
            self.log_queue_event("Image Compressor", source.name, "Done", note)
            self.ui_queue.put(("done", tid, str(output), note))
        except Exception as ex:
            self.log_queue_event("Image Compressor", task["input"].name, "Failed", str(ex))
            self.ui_queue.put(("error", tid, str(ex)))
