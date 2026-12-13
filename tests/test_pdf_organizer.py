import tempfile
import unittest
from pathlib import Path

from toolbox.features.pdf_assembly import PDFAssembly, fitz


@unittest.skipIf(fitz is None, "PyMuPDF is required")
class PDFAssemblyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = Path(self.temporary.name)
        self.model = PDFAssembly()
        for name, labels in (("first.pdf", ("A1", "A2", "A3")), ("second.pdf", ("B1", "B2"))):
            with fitz.open() as document:
                for label in labels:
                    page = document.new_page(width=320, height=440)
                    page.insert_text((40, 60), label, fontsize=24)
                document.save(self.folder / name)

    def tearDown(self):
        self.model.close()
        self.temporary.cleanup()

    def add_both(self):
        self.model.add(self.folder / "first.pdf")
        self.model.add(self.folder / "second.pdf")

    def test_merge_delete_reorder_and_render(self):
        self.add_both()
        self.model.delete({1, 3})
        selected = self.model.move({2}, -1)
        self.assertEqual(selected, {1})
        output = self.folder / "merged.pdf"
        self.model.export(output)
        with fitz.open(output) as document:
            self.assertEqual([page.get_text().strip() for page in document], ["A1", "B2", "A3"])
            self.assertTrue(all(page.get_pixmap().width == 320 for page in document))
        with fitz.open(self.folder / "first.pdf") as original:
            self.assertEqual(len(original), 3)

    def test_undo_add_delete_move(self):
        self.add_both()
        initial = self.model.pages.copy()
        self.model.delete({0})
        self.model.undo()
        self.assertEqual(self.model.pages, initial)
        self.model.move({1, 2}, 1)
        self.model.undo()
        self.assertEqual(self.model.pages, initial)
        self.model.undo()
        self.assertEqual(self.model.pages, [(0, 0), (0, 1), (0, 2)])

    def test_block_move_preserves_order_and_boundaries(self):
        self.add_both()
        selected = self.model.move({1, 2}, -1)
        self.assertEqual(selected, {0, 1})
        self.assertEqual(self.model.pages[:3], [(0, 1), (0, 2), (0, 0)])
        self.assertEqual(self.model.move(selected, -1), selected)

    def test_source_overwrite_is_rejected(self):
        self.add_both()
        with self.assertRaisesRegex(ValueError, "cannot be overwritten"):
            self.model.export(self.folder / "first.pdf")

    def test_empty_export_is_rejected_and_can_undo(self):
        self.add_both()
        self.model.delete(set(range(5)))
        with self.assertRaises(ValueError):
            self.model.export(self.folder / "empty.pdf")
        self.model.undo()
        self.assertEqual(len(self.model.pages), 5)

    def test_invalid_and_encrypted_sources_do_not_change_assembly(self):
        self.add_both()
        before = self.model.pages.copy()
        invalid = self.folder / "invalid.pdf"
        invalid.write_text("not a PDF")
        with self.assertRaises(Exception):
            self.model.add(invalid)
        encrypted = self.folder / "encrypted.pdf"
        with fitz.open(self.folder / "first.pdf") as source:
            source.save(
                encrypted, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="secret"
            )
        with self.assertRaisesRegex(ValueError, "password"):
            self.model.add(encrypted)
        self.assertEqual(self.model.pages, before)
        self.assertEqual(len(self.model.sources), 2)

    def test_failed_save_keeps_existing_destination(self):
        self.add_both()
        destination = self.folder / "existing.pdf"
        destination.write_bytes(b"existing contents")
        self.model.pages.append((99, 0))
        with self.assertRaises(IndexError):
            self.model.export(destination)
        self.assertEqual(destination.read_bytes(), b"existing contents")
        self.assertEqual(
            sorted(path.name for path in self.folder.iterdir()),
            ["existing.pdf", "first.pdf", "second.pdf"],
        )


if __name__ == "__main__":
    unittest.main()
