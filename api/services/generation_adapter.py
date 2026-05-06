from dataclasses import dataclass
from typing import Callable, Optional
import threading
from pathlib import Path

from services.subject_matting import MattedSubject, matte_subject
from services.shape_preprocessing import ShapeSubject, prepare_shape_subject


@dataclass
class GenerationInput:
    source_image_bytes: bytes
    matted_subject: MattedSubject
    shape_subject: ShapeSubject
    params: dict


def build_generation_input(source_image_bytes: bytes, params: dict) -> GenerationInput:
    matted_subject = matte_subject(source_image_bytes)
    shape_subject = prepare_shape_subject(matted_subject.bytes)
    generation_params = dict(params)
    generation_params.setdefault("subject_prompt", "single pet")
    generation_params.setdefault("preserve_black_fur", True)
    generation_params.setdefault("alpha_source", matted_subject.alpha_source)
    generation_params.setdefault("shape_preprocessing", "alpha_bbox_square_pad_neutral")
    generation_params.setdefault("shape_padding_ratio", shape_subject.padding_ratio)
    return GenerationInput(
        source_image_bytes=source_image_bytes,
        matted_subject=matted_subject,
        shape_subject=shape_subject,
        params=generation_params,
    )


def run_active_generator(
    generator,
    generation_input: GenerationInput,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    return generator.generate(
        generation_input.shape_subject.bytes,
        generation_input.params,
        progress_cb,
        cancel_event,
    )
