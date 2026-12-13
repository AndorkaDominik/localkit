"""Optional integrations; importing these never creates a window."""

try:
    from PIL import Image, ImageOps, ImageTk

    PIL_AVAILABLE = True
except ImportError:
    Image = None
    ImageTk = None
    ImageOps = None
    PIL_AVAILABLE = False

try:
    import yt_dlp

    YTDLP_AVAILABLE = True
except ImportError:
    yt_dlp = None
    YTDLP_AVAILABLE = False

try:
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    PYMUPDF_AVAILABLE = True
except ImportError:
    fitz = None
    PYMUPDF_AVAILABLE = False

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    DND_AVAILABLE = True
except ImportError:
    DND_FILES = None
    TkinterDnD = None
    DND_AVAILABLE = False
