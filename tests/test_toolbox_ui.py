"""Desktop integration checks; run with `py -m unittest -v` on Windows."""

import os
import tempfile
import time
import unittest
from pathlib import Path


@unittest.skipUnless(os.name == "nt" or os.environ.get("DISPLAY"), "Requires a desktop display")
class ToolboxUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from toolbox.app import ToolboxApp

        cls.temporary_config = tempfile.TemporaryDirectory()
        cls.app = ToolboxApp(
            auto_fetch=False, config_path=Path(cls.temporary_config.name) / "config.json"
        )
        cls.root = cls.app.root
        cls.errors = []
        cls.root.report_callback_exception = lambda *error: cls.errors.append(error)
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()
        cls.temporary_config.cleanup()

    def test_all_tools_fit_and_keep_settings(self):
        shell = self.app.shell
        self.assertEqual(len(shell.pages), 9)
        self.app.target_size_mb_var.set("6.5")
        for width, height in ((1320, 860), (1120, 740)):
            self.root.geometry(f"{width}x{height}")
            self.root.update()
            for index, (page, title, _) in enumerate(shell.pages):
                with self.subTest(size=(width, height), tool=title):
                    shell.buttons[index].invoke()
                    self.root.update()
                    self.assertTrue(page.winfo_ismapped())
                    self.assertEqual(shell.title.cget("text"), title)
                    self.assertEqual(sum(p.winfo_ismapped() for p, _, _ in shell.pages), 1)
                    self.check_visible_children(page)
        self.assertEqual(self.app.target_size_mb_var.get(), "6.5")
        self.assertFalse(self.errors)

    def check_visible_children(self, parent):
        for widget in parent.winfo_children():
            if not widget.winfo_manager():
                continue
            self.assertTrue(widget.winfo_ismapped(), str(widget))
            if parent.winfo_class() != "Canvas":
                self.assertGreaterEqual(widget.winfo_x(), 0, str(widget))
                self.assertGreaterEqual(widget.winfo_y(), 0, str(widget))
                self.assertLessEqual(
                    widget.winfo_x() + widget.winfo_width(), parent.winfo_width() + 2, str(widget)
                )
                self.assertLessEqual(
                    widget.winfo_y() + widget.winfo_height(), parent.winfo_height() + 2, str(widget)
                )
            self.check_visible_children(widget)

    def test_image_job_updates_the_new_workspace(self):
        from toolbox.dependencies import PIL_AVAILABLE

        if not PIL_AVAILABLE:
            self.skipTest("Pillow is required")
        from PIL import Image

        shell = self.app.shell
        shell.select(1)
        self.root.update()
        original_output = self.app.output_dir_var.get()
        try:
            with tempfile.TemporaryDirectory() as temporary:
                folder = Path(temporary)
                source = folder / "sample.png"
                Image.new("RGB", (640, 480), "#52d6bd").save(source)
                original_bytes = source.read_bytes()
                self.app.output_dir_var.set(str(folder))
                self.assertEqual(shell.output_label.cget("text"), str(folder))
                self.app.add_task(str(source), media="image")
                task = self.app.tasks[self.app.task_counter]
                deadline = time.monotonic() + 10
                while not task["done"] and not task["error"] and time.monotonic() < deadline:
                    self.root.update()
                    time.sleep(0.02)
                self.assertIsNone(task["error"])
                self.assertTrue(task["done"])
                self.assertTrue(Path(task["output"]).is_file())
                self.assertEqual(source.read_bytes(), original_bytes)
                self.assertEqual(str(task["open_btn"].cget("state")), "normal")
                self.assertEqual(str(task["download_btn"].cget("state")), "normal")
                self.assertFalse(self.app.image_canvas.empty_label.winfo_manager())
                self.assertFalse(self.errors)
        finally:
            self.app.output_dir_var.set(original_output)


if __name__ == "__main__":
    unittest.main()
