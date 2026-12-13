"""Image compression without GUI dependencies."""

import io
from pathlib import Path

from PIL import Image, ImageOps

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
IMAGE_PRESETS = {
    "Quality": (95, 4096),
    "Balanced": (82, 2560),
    "Small Size": (65, 1600),
    "Fast": (80, 2560),
}


def compress_image(
    source, output, preset="Balanced", target_bytes=0, progress_callback=None, status_callback=None
):
    source, output = Path(source), Path(output)
    quality, limit = IMAGE_PRESETS[preset]
    fmt = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}[output.suffix.lower()]
    with Image.open(source) as opened:
        if getattr(opened, "n_frames", 1) > 1:
            raise ValueError(
                "Animated / multi-page images are not supported. Export a single frame first."
            )
        image = ImageOps.exif_transpose(opened).convert(
            "RGBA" if "A" in opened.getbands() or "transparency" in opened.info else "RGB"
        )
    if fmt == "JPEG" and image.mode == "RGBA":
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.getchannel("A"))
        image = background
    image.thumbnail((limit, limit), Image.Resampling.LANCZOS)
    best = None
    scales = [1.0, 0.85, 0.7, 0.55, 0.4, 0.25, 0.12, 0.06, 0.02] if target_bytes else [1.0]
    qualities = [quality, 65, 45, 25, 10] if target_bytes and fmt != "PNG" else [quality]
    total = len(scales) * len(qualities)
    step = 0
    reached = False
    for scale in scales:
        resized = image.resize(
            (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
            Image.Resampling.LANCZOS,
        )
        for q in sorted(set(qualities), reverse=True):
            step += 1
            if status_callback:
                status_callback(f"Pass {step}: {resized.width} x {resized.height}, quality {q}")
            buffer = io.BytesIO()
            options = {"optimize": preset != "Fast"}
            if fmt == "PNG":
                options["compress_level"] = 6 if preset == "Fast" else 9
            else:
                options["quality"] = q
                if fmt == "JPEG":
                    options["progressive"] = True
                else:
                    options["method"] = 2 if preset == "Fast" else 6
            resized.save(buffer, format=fmt, **options)
            data = buffer.getvalue()
            if best is None or len(data) < len(best):
                best = data
            if progress_callback:
                progress_callback(step / total * 100)
            if target_bytes and len(best) <= target_bytes:
                reached = True
                break
        if reached:
            break
    # Keep an already smaller original when the output format is unchanged.
    source_format = Image.registered_extensions().get(source.suffix.lower())
    if source_format == fmt and source.stat().st_size < len(best):
        best = source.read_bytes()
    # Exclusive creation prevents simultaneous jobs from overwriting each other.
    with output.open("xb") as handle:
        handle.write(best)
    if progress_callback:
        progress_callback(100)
    return {
        "output": output,
        "best_size": len(best),
        "target_bytes": target_bytes,
        "met_target": not target_bytes or len(best) <= target_bytes,
    }
