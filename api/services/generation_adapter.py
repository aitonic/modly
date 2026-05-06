from dataclasses import dataclass
from typing import Callable, Optional
import threading
from pathlib import Path

from services.subject_matting import MattedSubject, matte_subject


@dataclass
class GenerationInput:
    source_image_bytes: bytes
    matted_subject: MattedSubject
    params: dict


def build_generation_input(source_image_bytes: bytes, params: dict) -> GenerationInput:
    matted_subject = matte_subject(source_image_bytes)
    generation_params = dict(params)
    generation_params.setdefault("subject_prompt", "single pet")
    generation_params.setdefault("preserve_black_fur", True)
    generation_params.setdefault("alpha_source", matted_subject.alpha_source)
    return GenerationInput(
        source_image_bytes=source_image_bytes,
        matted_subject=matted_subject,
        params=generation_params,
    )


def run_active_generator(
    generator,
    generation_input: GenerationInput,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    return generator.generate(
        generation_input.matted_subject.bytes,
        generation_input.params,
        progress_cb,
        cancel_event,
    )
