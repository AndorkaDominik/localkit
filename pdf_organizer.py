"""Visual PDF assembly without changing the source documents."""

from collections import OrderedDict
from pathlib import Path
import os
import queue
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None


class PDFAssembly:
    def __init__(self):
        self.sources = []
        self.pages = []  # (source index, original zero-based page index)
        self.history = []
        self.lock = threading.RLock()

    def add(self, path):
        if fitz is None:
            raise RuntimeError("Install PyMuPDF: py -m pip install PyMuPDF")
        document = fitz.open(str(path))
        if not document.is_pdf or document.needs_pass or not len(document):
            document.close()
            raise ValueError("Select a non-empty PDF without password protection.")
        source_id = len(self.sources)
        self.history.append(self.pages.copy())
        self.sources.append((Path(path).resolve(), document))
        self.pages.extend((source_id, page) for page in range(len(document)))

    def delete(self, selected):
        if selected:
            self.history.append(self.pages.copy())
            self.pages = [page for i, page in enumerate(self.pages) if i not in selected]

    def move(self, selected, direction):
        updated = set(selected)
        before = self.pages.copy()
        indices = sorted(selected, reverse=direction > 0)
        for index in indices:
            target = index + direction
            if 0 <= target < len(self.pages) and target not in updated:
                self.pages[index], self.pages[target] = self.pages[target], self.pages[index]
                updated.remove(index)
                updated.add(target)
        if before != self.pages:
            self.history.append(before)
        return updated

    def undo(self):
        if self.history:
            self.pages = self.history.pop()

    def export(self, destination):
        destination = Path(destination).resolve()
        if not self.pages:
            raise ValueError("Add at least one page before saving.")
        if any(destination == path or (destination.exists() and os.path.samefile(destination, path))
               for path, _ in self.sources):
            raise ValueError("Choose a new file; source PDFs cannot be overwritten.")
        descriptor, temporary = tempfile.mkstemp(suffix=".pdf", dir=destination.parent)
        os.close(descriptor)
        try:
            with self.lock, fitz.open() as result:
                # Insert contiguous runs together, preserving links within each run.
                index = 0
                while index < len(self.pages):
                    source, first = self.pages[index]
                    last = first
                    index += 1
                    while index < len(self.pages) and self.pages[index] == (source, last + 1):
                        last += 1
                        index += 1
                    result.insert_pdf(self.sources[source][1], from_page=first, to_page=last)
                result.save(temporary, garbage=4, deflate=True)
            os.replace(temporary, destination)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def close(self):
        with self.lock:
            for _, document in self.sources:
                document.close()
            self.sources.clear()
            self.pages.clear()
            self.history.clear()


class PDFOrganizer(ttk.Frame):
    CARD_W, CARD_H = 164, 222

    def __init__(self, parent, output_folder, dnd_type=None):
        super().__init__(parent, padding=10)
        self.model = PDFAssembly()
        self.output_folder = output_folder
        self.selected = set()
        self.cache = OrderedDict()
        self.busy = False
        self.events = queue.Queue()
        self.render_job = None
        self.columns = 1
        self.controls = []
        ttk.Label(self, text="Merge PDFs & organize pages", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(self, text="Add PDFs in order. Click pages to select them; double-click for a larger preview.",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 8))
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")
        for label, command in (("Add PDFs", self.add_files), ("Delete selected", self.delete),
                               ("Move earlier", lambda: self.move(-1)),
                               ("Move later", lambda: self.move(1)), ("Undo", self.undo),
                               ("Clear", self.clear)):
            button = ttk.Button(toolbar, text=label, command=command)
            button.pack(side="left", padx=(0, 4))
            self.controls.append(button)
        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=6)
        for label, command in (("Select all", self.select_all), ("Deselect", self.deselect)):
            button = ttk.Button(actions, text=label, command=command)
            button.pack(side="left", padx=(0, 4))
            self.controls.append(button)
        self.save_button = ttk.Button(actions, text="Save merged PDF...", command=self.save, style="Accent.TButton")
        self.save_button.pack(side="right")
        self.controls.append(self.save_button)
        area = ttk.Frame(self)
        area.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(area, background="#121722", highlightthickness=0, yscrollincrement=24)
        scrollbar = ttk.Scrollbar(area, orient="vertical", command=self.scroll)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.refresh())
        self.canvas.bind("<MouseWheel>", self.wheel)
        self.canvas.bind("<Button-4>", lambda _: self.scroll("scroll", -3, "units"))
        self.canvas.bind("<Button-5>", lambda _: self.scroll("scroll", 3, "units"))
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Double-Button-1>", self.preview)
        self.canvas.bind("<Delete>", lambda _: self.delete())
        self.canvas.bind("<Control-z>", lambda _: self.undo())
        if dnd_type:
            self.canvas.drop_target_register(dnd_type)
            self.canvas.dnd_bind("<<Drop>>", self.drop)
        self.status = tk.StringVar(value="Add or drop PDFs here. Sources are kept unchanged.")
        ttk.Label(self, textvariable=self.status, style="Muted.TLabel", wraplength=760).pack(anchor="w", pady=(6, 0))
        self.bind("<Destroy>", self.destroyed, add="+")
        self.poll_job = self.after(100, self.poll)

    def destroyed(self, event):
        if event.widget is self:
            if self.render_job:
                self.after_cancel(self.render_job)
            self.after_cancel(self.poll_job)
            self.model.close()

    def add_files(self):
        paths = filedialog.askopenfilenames(parent=self, title="Add PDF files", filetypes=[("PDF", "*.pdf")])
        self.add_paths(paths)

    def drop(self, event):
        self.add_paths(self.tk.splitlist(event.data))

    def add_paths(self, paths):
        if self.busy:
            return
        errors = []
        for path in paths:
            try:
                self.model.add(path)
            except Exception as error:
                errors.append(f"{Path(path).name}: {error}")
        self.refresh()
        if errors:
            messagebox.showwarning("Could not add PDF", "\n".join(errors), parent=self)

    def select_all(self):
        self.selected = set(range(len(self.model.pages)))
        self.refresh()

    def deselect(self):
        self.selected.clear()
        self.refresh()

    def delete(self):
        if not self.busy:
            self.model.delete(self.selected)
            self.deselect()

    def move(self, direction):
        if not self.busy:
            self.selected = self.model.move(self.selected, direction)
            self.refresh()

    def undo(self):
        if not self.busy:
            self.model.undo()
            self.deselect()

    def clear(self):
        if self.busy:
            return
        if self.model.sources and not messagebox.askyesno("Clear pages", "Discard this assembly? Source files will be kept.", parent=self):
            return
        self.model.close()
        self.cache.clear()
        self.deselect()

    def scroll(self, *args):
        self.canvas.yview(*args)
        self.schedule_render()

    def wheel(self, event):
        self.scroll("scroll", -int(event.delta / 120), "units")
        return "break"

    def refresh(self):
        self.columns = max(1, self.canvas.winfo_width() // self.CARD_W)
        rows = (len(self.model.pages) + self.columns - 1) // self.columns
        self.canvas.configure(scrollregion=(0, 0, self.columns * self.CARD_W, rows * self.CARD_H))
        if not self.busy:
            self.status.set(f"{len(self.model.pages)} pages | {len(self.selected)} selected | {len(self.model.sources)} source PDFs")
        self.save_button.configure(state="normal" if self.model.pages and not self.busy else "disabled")
        self.schedule_render()

    def schedule_render(self):
        if self.render_job:
            self.after_cancel(self.render_job)
        self.render_job = self.after(20, self.render)

    def thumbnail(self, source, page_number):
        key = (source, page_number)
        if key not in self.cache:
            with self.model.lock:
                page = self.model.sources[source][1][page_number]
                scale = min(140 / page.rect.width, 170 / page.rect.height)
                pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            self.cache[key] = tk.PhotoImage(data=pixmap.tobytes("ppm"), format="PPM", master=self)
        self.cache.move_to_end(key)
        return self.cache[key]

    def render(self):
        self.render_job = None
        if self.busy:
            return
        self.canvas.delete("all")
        if not self.model.pages:
            self.canvas.create_text(24, 35, anchor="nw", fill="#9FB0CF", text="Add or drop PDF files to see their pages here.")
            return
        top = max(0, int(self.canvas.canvasy(0)) // self.CARD_H)
        bottom = int(self.canvas.canvasy(self.canvas.winfo_height())) // self.CARD_H + 1
        visible = set()
        for index in range(top * self.columns, min(len(self.model.pages), bottom * self.columns)):
            source, page_number = self.model.pages[index]
            visible.add((source, page_number))
            x = (index % self.columns) * self.CARD_W + 4
            y = (index // self.columns) * self.CARD_H + 4
            self.canvas.create_rectangle(x, y, x + 156, y + 214,
                                         fill="#234E73" if index in self.selected else "#222C40",
                                         outline="#3DA9FC" if index in self.selected else "#425271", width=2)
            try:
                photo = self.thumbnail(source, page_number)
                self.canvas.create_image(x + 78, y + 88, image=photo)
            except Exception:
                self.canvas.create_text(x + 78, y + 88, text="Preview unavailable", fill="#ff8080", width=140)
            name = self.model.sources[source][0].name
            if len(name) > 22:
                name = name[:19] + "..."
            self.canvas.create_text(x + 78, y + 185, text=f"{index + 1}. {name}", fill="#EAF1FF", width=148)
            self.canvas.create_text(x + 78, y + 203, text=f"Source page {page_number + 1}", fill="#9FB0CF")
        for key in list(self.cache):
            if len(self.cache) <= max(80, len(visible)):
                break
            if key not in visible:
                del self.cache[key]

    def index_at(self, event):
        column = int(self.canvas.canvasx(event.x)) // self.CARD_W
        row = int(self.canvas.canvasy(event.y)) // self.CARD_H
        index = row * self.columns + column
        return index if 0 <= column < self.columns and 0 <= index < len(self.model.pages) else None

    def click(self, event):
        if self.busy:
            return
        self.canvas.focus_set()
        index = self.index_at(event)
        if index is not None:
            if index in self.selected:
                self.selected.remove(index)
            else:
                self.selected.add(index)
            self.refresh()

    def preview(self, event):
        if self.busy:
            return
        index = self.index_at(event)
        if index is None:
            return
        source, page_number = self.model.pages[index]
        try:
            with self.model.lock:
                page = self.model.sources[source][1][page_number]
                scale = min(900 / page.rect.width, 650 / page.rect.height)
                pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            window = tk.Toplevel(self)
            window.title(f"{self.model.sources[source][0].name} - page {page_number + 1}")
            photo = tk.PhotoImage(data=pixmap.tobytes("ppm"), format="PPM", master=window)
            label = tk.Label(window, image=photo)
            label.image = photo
            label.pack()
        except Exception as error:
            messagebox.showerror("Preview failed", str(error), parent=self)

    def save(self):
        if self.busy or not self.model.pages:
            return
        destination = filedialog.asksaveasfilename(parent=self, title="Save merged PDF",
                                                  initialdir=self.output_folder(), initialfile="merged.pdf",
                                                  defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
        if not destination:
            return
        self.busy = True
        for button in self.controls:
            button.configure(state="disabled")
        self.status.set("Saving PDF...")

        def worker():
            try:
                self.model.export(destination)
                self.events.put((True, destination))
            except Exception as error:
                self.events.put((False, str(error)))

        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            success, result = self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            for button in self.controls:
                button.configure(state="normal")
            self.refresh()
            self.status.set(f"Saved: {result}" if success else f"Save failed: {result}")
            if not success:
                messagebox.showerror("Save failed", result, parent=self)
        self.poll_job = self.after(100, self.poll)
