import io
from dataclasses import dataclass

from PIL import Image, ImageOps


MAX_IMAGE_DIMENSION = 1024


@dataclass
class NormalizedImage:
    bytes: bytes
    width: int
    height: int
    mode: str


def normalize_uploaded_image(image_bytes: bytes) -> NormalizedImage:
    try:
        image = Image.open(io.BytesIO(image_bytes))
        image.verify()
        image = Image.open(io.BytesIO(image_bytes))
    except Exception as exc:
        raise ValueError("uploaded file is not a valid image") from exc

    image = ImageOps.exif_transpose(image)
    image = image.convert("RGBA")
    image.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION), Image.LANCZOS)

    output = io.BytesIO()
    image.save(output, format="PNG")
    return NormalizedImage(
        bytes=output.getvalue(),
        width=image.width,
        height=image.height,
        mode=image.mode,
    )
