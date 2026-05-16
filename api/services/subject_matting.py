import io
from dataclasses import dataclass

import numpy as np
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
    image = _apply_solid_background_alpha(image)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return MattedSubject(
        bytes=output.getvalue(),
        width=image.width,
        height=image.height,
        mode=image.mode,
        alpha_source="matting",
    )


def _apply_solid_background_alpha(image: Image.Image) -> Image.Image:
    alpha = np.asarray(image.getchannel("A"), dtype=np.uint8)
    if float((alpha > 8).mean()) < 0.98:
        return image

    rgba = np.asarray(image, dtype=np.uint8)
    rgb = rgba[:, :, :3].astype(np.int16)
    height, width = alpha.shape
    edge = max(2, min(width, height) // 32)
    samples = np.concatenate([
        rgb[:edge, :, :].reshape(-1, 3),
        rgb[-edge:, :, :].reshape(-1, 3),
        rgb[:, :edge, :].reshape(-1, 3),
        rgb[:, -edge:, :].reshape(-1, 3),
    ])
    background = np.median(samples, axis=0)
    edge_delta = np.linalg.norm(samples - background, axis=1)
    if float(np.percentile(edge_delta, 95)) > 10.0:
        return image

    delta = np.linalg.norm(rgb - background, axis=2)
    foreground = delta > 18.0
    if float(foreground.mean()) < 0.02 or float(foreground.mean()) > 0.90:
        return image

    result = rgba.copy()
    result[:, :, 3] = np.where(foreground, 255, 0).astype(np.uint8)
    return Image.fromarray(result, mode="RGBA")
