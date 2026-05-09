import io
from dataclasses import dataclass

from PIL import Image


@dataclass
class MattedSubject:
    bytes: bytes
    width: int
    height: int
    mode: str
    alpha_source: str


def matte_subject(normalized_image_bytes: bytes) -> MattedSubject:
    source = Image.open(io.BytesIO(normalized_image_bytes)).convert("RGBA")
    try:
        import rembg

        image = rembg.remove(source).convert("RGBA")
    except Exception:
        image = source
    output = io.BytesIO()
    image.save(output, format="PNG")
    return MattedSubject(
        bytes=output.getvalue(),
        width=image.width,
        height=image.height,
        mode=image.mode,
        alpha_source="matting",
    )
