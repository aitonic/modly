import io
from dataclasses import dataclass

from PIL import Image


SHAPE_IMAGE_SIZE = 512
SHAPE_BACKGROUND = (242, 242, 242, 0)
SHAPE_PADDING_RATIO = 0.2


@dataclass
class ShapeSubject:
    bytes: bytes
    width: int
    height: int
    padding_ratio: float


def prepare_shape_subject(image_bytes: bytes, padding_ratio: float = SHAPE_PADDING_RATIO) -> ShapeSubject:
    image = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    alpha_bbox = image.getchannel("A").getbbox()
    if alpha_bbox is None:
        raise ValueError("matted subject has no visible alpha")

    left, top, right, bottom = alpha_bbox
    subject_width = right - left
    subject_height = bottom - top
    padding = int(max(subject_width, subject_height) * padding_ratio)
    left = max(0, left - padding)
    top = max(0, top - padding)
    right = min(image.width, right + padding)
    bottom = min(image.height, bottom + padding)

    cropped = image.crop((left, top, right, bottom))
    canvas_size = max(cropped.width, cropped.height)
    square = Image.new("RGBA", (canvas_size, canvas_size), SHAPE_BACKGROUND)
    square.alpha_composite(
        cropped,
        ((canvas_size - cropped.width) // 2, (canvas_size - cropped.height) // 2),
    )
    prepared = square.resize((SHAPE_IMAGE_SIZE, SHAPE_IMAGE_SIZE), Image.LANCZOS)

    output = io.BytesIO()
    prepared.save(output, format="PNG")
    return ShapeSubject(
        bytes=output.getvalue(),
        width=prepared.width,
        height=prepared.height,
        padding_ratio=padding_ratio,
    )
