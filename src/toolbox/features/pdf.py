"""Target-size PDF compression and its workspace."""

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from toolbox.dependencies import DND_AVAILABLE, DND_FILES, PYMUPDF_AVAILABLE, fitz
from toolbox.ui.theme import card, drop_area, guide_panel


class PDFTools:
    """Target-size PDF compression and its workspace."""

    def build_pdf_page(self):
        self.pdf_input_var = tk.StringVar()
        self.pdf_target_mb_var = tk.StringVar(value="25")
        self.pdf_output_dir_var = tk.StringVar(value=self.output_default)
        self.pdf_status_var = tk.StringVar(value="Ready")
        guide_panel(
            self.pdf_tab,
            "A smaller document",
            [
                ("Choose a PDF", "Browse for a document or drop it into the file area."),
                ("Set your target", "Enter the size in MB and choose where the result will go."),
                ("Compress & save", "Start compression and follow its progress here."),
            ],
            "Very small targets can reduce visual quality. The result is best effort.",
        )
        self.pdf_wrap = card(self.pdf_tab, padding=22)
        self.pdf_wrap.pack(fill="both", expand=True)
        ttk.Label(
            self.pdf_wrap, text="Compress a PDF to a target size", font=("Segoe UI", 12, "bold")
        ).pack(anchor="w")
        ttk.Label(
            self.pdf_wrap,
            text="The result is best effort: complex PDFs may not fit below the requested size without visible quality loss.",
            style="Muted.TLabel",
            wraplength=420,
        ).pack(anchor="w", pady=(4, 16))
        self.pdf_file_row = ttk.Frame(self.pdf_wrap)
        self.pdf_file_row.pack(fill="x", pady=(0, 10))
        ttk.Label(self.pdf_file_row, text="PDF file", width=18).pack(side="left")
        ttk.Entry(self.pdf_file_row, textvariable=self.pdf_input_var).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        ttk.Button(self.pdf_file_row, text="Browse", command=self.choose_pdf_file).pack(side="left")
        self.pdf_target_row = ttk.Frame(self.pdf_wrap)
        self.pdf_target_row.pack(fill="x", pady=(0, 10))
        ttk.Label(self.pdf_target_row, text="Target size (MB)", width=18).pack(side="left")
        ttk.Entry(self.pdf_target_row, textvariable=self.pdf_target_mb_var, width=10).pack(
            side="left"
        )
        ttk.Label(self.pdf_target_row, text="Example: 25", style="Muted.TLabel").pack(
            side="left", padx=(8, 0)
        )
        self.pdf_output_row = ttk.Frame(self.pdf_wrap)
        self.pdf_output_row.pack(fill="x", pady=(0, 16))
        ttk.Label(self.pdf_output_row, text="Output folder", width=18).pack(side="left")
        ttk.Entry(self.pdf_output_row, textvariable=self.pdf_output_dir_var).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        ttk.Button(self.pdf_output_row, text="Browse", command=self.choose_pdf_output_folder).pack(
            side="left"
        )
        self.pdf_drop = drop_area(
            self.pdf_wrap, "Drop a PDF here or click to browse", self.choose_pdf_file
        )
        self.pdf_drop.pack(fill="x", pady=(0, 14))
        if DND_AVAILABLE:
            self.pdf_drop.drop_target_register(DND_FILES)
            self.pdf_drop.dnd_bind("<<Drop>>", self.on_pdf_drop)
        else:
            self.pdf_drop.config(text="+   Click to choose a PDF")
        self.pdf_compress_btn = ttk.Button(
            self.pdf_wrap,
            text="Compress PDF",
            command=self.start_pdf_compression,
            style="Accent.TButton",
        )
        self.pdf_compress_btn.pack(anchor="w", pady=(0, 12))
        self.pdf_progress = ttk.Progressbar(self.pdf_wrap, maximum=100, value=0)
        self.pdf_progress.pack(fill="x", pady=(0, 8))
        ttk.Label(self.pdf_wrap, textvariable=self.pdf_status_var, style="Muted.TLabel").pack(
            anchor="w"
        )

    def unique_pdf_output_path(self, base_dir, stem):
        candidate = Path(base_dir) / f"{stem}_compressed.pdf"
        if not candidate.exists():
            return candidate
        idx = 1
        while True:
            candidate = Path(base_dir) / f"{stem}_compressed_{idx}.pdf"
            if not candidate.exists():
                return candidate
            idx += 1

    def compress_pdf_with_target(self, src_path, output_path, target_bytes, progress_callback=None):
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
                        str(attempt_path), garbage=4, deflate=True, clean=True, pretty=False
                    )
                else:
                    compressed_document = fitz.open()
                    matrix = fitz.Matrix(scale, scale)
                    for page in source_document:
                        pixmap = page.get_pixmap(matrix=matrix, alpha=False)
                        image_bytes = pixmap.tobytes("jpeg", jpg_quality=quality)
                        new_page = compressed_document.new_page(
                            width=page.rect.width, height=page.rect.height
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

    def choose_pdf_file(self):
        selected = filedialog.askopenfilename(
            title="Select PDF file", filetypes=[("PDF files", "*.pdf")]
        )
        if selected:
            self.pdf_input_var.set(selected)

    def on_pdf_drop(self, event):
        paths = self.normalize_dropped_paths(event.data)
        pdf_paths = [path for path in paths if Path(path).suffix.lower() == ".pdf"]
        if not pdf_paths:
            self.pdf_status_var.set("Drop a PDF file here.")
            return
        self.pdf_input_var.set(pdf_paths[0])
        self.pdf_status_var.set(f"Selected: {Path(pdf_paths[0]).name}")

    def choose_pdf_output_folder(self):
        selected = filedialog.askdirectory(title="Select PDF output folder")
        if selected:
            self.pdf_output_dir_var.set(selected)

    def start_pdf_compression(self):
        source = Path(self.pdf_input_var.get().strip())
        if not source.exists() or source.suffix.lower() != ".pdf":
            self.pdf_status_var.set("Select a valid PDF file.")
            return
        try:
            target_mb = float(self.pdf_target_mb_var.get().strip().replace(",", "."))
            if target_mb <= 0:
                raise ValueError
        except ValueError:
            self.pdf_status_var.set("Target size must be greater than 0 MB.")
            return
        self.pdf_compress_btn.config(state="disabled")
        self.pdf_progress["value"] = 0
        self.pdf_status_var.set("Compressing PDF...")
        threading.Thread(
            target=self.pdf_compression_worker,
            args=(source, int(target_mb * 1024 * 1024)),
            daemon=True,
        ).start()

    def pdf_compression_worker(self, source, target_bytes):
        try:
            out_dir = (
                Path(self.pdf_output_dir_var.get().strip())
                if self.pdf_output_dir_var.get().strip()
                else Path.home() / "Desktop"
            )
            out_dir.mkdir(parents=True, exist_ok=True)
            output_path = self.unique_pdf_output_path(out_dir, source.stem)
            result = self.compress_pdf_with_target(
                source,
                output_path,
                target_bytes,
                progress_callback=lambda pct: self.ui_queue.put(("pdf_progress", pct)),
            )
            self.ui_queue.put(("pdf_done", result))
        except Exception as ex:
            self.ui_queue.put(("pdf_error", str(ex)))
