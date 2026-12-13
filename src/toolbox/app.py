"""Composition root: owns application state and assembles the feature workspaces."""

import queue
import tkinter as tk

from toolbox.dependencies import DND_AVAILABLE, PIL_AVAILABLE, YTDLP_AVAILABLE, TkinterDnD
from toolbox.features.images import ImageTools
from toolbox.features.jobs import JobTools
from toolbox.features.pdf import PDFTools
from toolbox.features.playlists import PlaylistTools
from toolbox.features.presets import PresetTools
from toolbox.features.system import SystemTools
from toolbox.features.video import VideoTools
from toolbox.features.youtube import YouTubeTools
from toolbox.ui.layout import WorkspaceLayout
from toolbox.ui.theme import configure_theme


class ToolboxApp(
    SystemTools,
    VideoTools,
    ImageTools,
    PDFTools,
    YouTubeTools,
    PlaylistTools,
    JobTools,
    PresetTools,
    WorkspaceLayout,
):
    """One desktop session, with feature methods operating on explicit instance state."""

    def __init__(self, *, auto_fetch=True, config_path=None):
        self.ffmpeg_path = None
        self.tasks = {}
        self.task_counter = 0
        self.ui_queue = queue.Queue()
        self.yt_download_running = False
        self.channel_fetch_running = False
        self.channel_playlists = []
        self.channel_videos = []
        self.channel_batch_running = False
        self.channel_thumb_labels = {}
        self.channel_thumb_images = {}
        self.queue_event_log = []
        from toolbox.constants import CONFIG_PATH

        self.config_path = CONFIG_PATH
        if config_path is not None:
            from pathlib import Path

            self.config_path = Path(config_path)
        self.root = TkinterDnD.Tk() if DND_AVAILABLE else tk.Tk()
        self.style = configure_theme(self.root)
        self.build_shell_page()
        self.build_video_page()
        self.build_images_page()
        self.build_pdf_page()
        self.build_youtube_page()
        self.build_playlists_page()
        self.build_jobs_page()
        self.build_presets_page()
        self.build_system_page()
        self.status_label = self.shell.status
        if not PIL_AVAILABLE:
            self.channel_status_var.set(
                "Tip: install Pillow for thumbnails (py -m pip install Pillow)"
            )
        self.refresh_queue_manager_view()
        if auto_fetch and YTDLP_AVAILABLE and self.channel_url_var.get().strip():
            self.root.after(350, self.start_channel_fetch_playlists)
        if self.resolve_ffmpeg():
            self.set_global_status("Ready", "#aaaaaa")
        else:
            self.set_global_status("FFmpeg missing. Click 'FFmpeg setup'.", "#ff8080")
        self.process_ui_queue()

    def run(self):
        self.root.mainloop()


def main():
    ToolboxApp().run()
