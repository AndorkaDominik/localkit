"""Application defaults and supported presets."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

CONFIG_PATH = Path.home() / ".offline_mp4_compressor.json"

CHANNEL_THUMBNAIL_SIZE = (200, 113)

MAX_QUEUE_EVENTS = 500

RESOLUTION_MAP = {
    "Best available": None,
    "2160p (4K)": 2160,
    "1440p": 1440,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
    "360p": 360,
    "Worst available": "worst",
}

CHANNEL_BULK_MODE_MAP = {
    "Video (MP4)": "video",
    "Video Compressed": "video_compressed",
    "MP3": "mp3",
    "MP3 Compressed": "mp3_compressed",
}

COMPRESS_PRESETS = {
    "Balanced": {"scale": 1280, "crf": 30, "preset": "medium", "audio_k": 96},
    "Quality": {"scale": 1920, "crf": 24, "preset": "slow", "audio_k": 128},
    "Small Size": {"scale": 960, "crf": 34, "preset": "medium", "audio_k": 72},
    "Fast": {"scale": 1280, "crf": 30, "preset": "veryfast", "audio_k": 96},
}

ACCENT_DARK = "#328f80"
