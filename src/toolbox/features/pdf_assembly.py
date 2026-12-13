"""PDF page assembly and safe export, independent of the desktop UI."""

import os
import tempfile
import threading
from pathlib import Path

from toolbox.dependencies import fitz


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
        if any(
            destination == path or (destination.exists() and os.path.samefile(destination, path))
            for path, _ in self.sources
        ):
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
