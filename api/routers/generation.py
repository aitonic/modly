import asyncio
import json
import threading
import traceback
import uuid
from typing import Dict, Optional
from pathlib import Path
from fastapi import APIRouter, File, Form, UploadFile, HTTPException, BackgroundTasks
from services.generators.base import smooth_progress, GenerationCancelled

import re as _re
from services.generator_registry import generator_registry, WORKSPACE_DIR
from services.apple_silicon import AppleSiliconIncompatible, ensure_apple_silicon_compatible
from services.generation_readiness import generation_service_readiness as generation_service_ready
from services.generation_adapter import build_generation_input, run_active_generator
from services.glb_validation import validate_generated_glb
from services.image_preprocessing import normalize_uploaded_image
from schemas.generation import JobStatus

router = APIRouter(tags=["generation"])

_jobs: Dict[str, JobStatus] = {}
_cancelled: set = set()
_cancel_events: Dict[str, threading.Event] = {}

GB = 1024 ** 3


def available_memory_bytes() -> int:
    try:
        import psutil

        return int(psutil.virtual_memory().available)
    except Exception:
        return 8 * GB


def build_generation_params(
    remesh: Optional[str],
    enable_texture: Optional[bool],
    texture_resolution: Optional[int],
    model_params,
) -> dict:
    params = dict(model_params) if isinstance(model_params, dict) else {}
    params.update({
        "device_preference": "mps",
        "allow_cpu_fallback": False,
        "material_fallback_order": ["texture", "vertex_color", "material_color"],
        "complete_shape_fallback": True,
    })
    params.setdefault("require_alpha_texture", True)
    if enable_texture is None:
        params["enable_texture"] = True
    if texture_resolution is None:
        params["texture_resolution"] = 512
    if remesh is not None:
        params["remesh"] = remesh
    if enable_texture is not None:
        params["enable_texture"] = enable_texture
    if texture_resolution is not None:
        params["texture_resolution"] = texture_resolution
    for key in ("convert_weights", "rewrite_model_weights", "quantize_weights_for_mps"):
        params.pop(key, None)
    return params


def build_generation_params_for_memory(params: dict, available_bytes: int) -> dict:
    result = dict(params)
    if available_bytes < 6 * GB and result.get("enable_texture"):
        result["texture_resolution"] = min(int(result.get("texture_resolution", 512)), 512)
    return result


def require_textured_output(params: dict, color_source: str) -> None:
    if params.get("enable_texture") and color_source != "texture":
        raise RuntimeError(
            "Texture generation did not produce a textured GLB. "
            f"Detected color_source={color_source!r}."
        )


def detect_color_source(output_path: Path) -> str:
    import numpy as np
    import trimesh

    loaded = trimesh.load(output_path, force="scene")
    geometries = loaded.geometry.values() if hasattr(loaded, "geometry") else [loaded]

    saw_material_color = False
    for mesh in geometries:
        visual = getattr(mesh, "visual", None)
        if visual is None:
            continue

        material = getattr(visual, "material", None)
        if getattr(material, "image", None) is not None:
            return "texture"
        if getattr(material, "baseColorTexture", None) is not None:
            return "texture"
        if getattr(visual, "kind", None) == "texture" and getattr(visual, "uv", None) is not None:
            return "texture"

        vertex_colors = getattr(visual, "vertex_colors", None)
        if vertex_colors is not None and len(vertex_colors):
            colors = np.asarray(vertex_colors)[:, :3]
            unique = np.unique(colors, axis=0)
            if len(unique) > 1:
                return "vertex_color"
            if len(unique) == 1 and _is_meaningful_uniform_color(unique[0]):
                saw_material_color = True

        face_colors = getattr(visual, "face_colors", None)
        if face_colors is not None and len(face_colors):
            colors = np.asarray(face_colors)[:, :3]
            unique = np.unique(colors, axis=0)
            if len(unique) == 1 and _is_meaningful_uniform_color(unique[0]):
                saw_material_color = True

        diffuse = getattr(material, "diffuse", None)
        if diffuse is not None and _is_meaningful_uniform_color(np.asarray(diffuse)[:3]):
            saw_material_color = True

    return "material_color" if saw_material_color else "none"


def safe_detect_color_source(output_path: Path) -> str:
    try:
        return detect_color_source(output_path)
    except Exception:
        return "none"


def _is_meaningful_uniform_color(rgb) -> bool:
    values = [int(v) for v in rgb]
    if values in ([255, 255, 255], [102, 102, 102]):
        return False
    return len(set(values)) > 1


@router.post("/from-image")
async def generate_from_image(
    background_tasks: BackgroundTasks,
    image: UploadFile = File(...),
    model_id: Optional[str] = Form(None),
    collection: str = Form("Default"),
    remesh: str = Form("quad"),
    enable_texture: Optional[bool] = Form(None),
    texture_resolution: Optional[int] = Form(None),
    params: str = Form("{}"),
):
    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(400, "File must be an image")

    if remesh not in ("quad", "triangle", "none"):
        raise HTTPException(400, "remesh must be 'quad', 'triangle', or 'none'")

    if model_id is None:
        ready, reason = generation_service_ready()
        if not ready:
            raise HTTPException(503, reason)
        if available_memory_bytes() < 4 * GB:
            raise HTTPException(503, "Not enough memory for generation")

    # Sanitize collection name: strip, forbid path separators and special chars
    collection = collection.strip()
    if not collection or _re.search(r'[/:*?"<>|\\]', collection):
        collection = "Default"

    target_model_id = model_id
    if target_model_id is None:
        try:
            target_model_id = generator_registry.active_status()["id"]
        except Exception as e:
            raise HTTPException(503, str(e))

    try:
        manifest = generator_registry.get_manifest(target_model_id)
    except KeyError:
        raise HTTPException(400, f"Unknown model ID: {target_model_id}")

    try:
        ensure_apple_silicon_compatible(manifest)
    except AppleSiliconIncompatible as exc:
        raise HTTPException(503, str(exc))

    # Verify the requested model exists in the registry
    try:
        generator_registry.get_generator(target_model_id)
    except ValueError as e:
        raise HTTPException(400, str(e))

    if model_id is not None:
        generator_registry.switch_model(target_model_id)

    # Parse model-specific params from JSON and merge with common fields
    try:
        model_params = json.loads(params)
    except (json.JSONDecodeError, TypeError):
        model_params = {}

    job_id      = str(uuid.uuid4())
    image_bytes = await image.read()
    try:
        normalized_image = normalize_uploaded_image(image_bytes)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    full_params = build_generation_params_for_memory(
        build_generation_params(remesh, enable_texture, texture_resolution, model_params),
        available_memory_bytes(),
    )

    job = JobStatus(job_id=job_id, status="pending", progress=0)
    _jobs[job_id] = job
    _cancel_events[job_id] = threading.Event()

    background_tasks.add_task(_run_generation, job_id, normalized_image.bytes, full_params, collection)

    return {"job_id": job_id}



@router.get("/status/{job_id}")
async def job_status(job_id: str):
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(404, f"Job {job_id} not found")
    return job


@router.post("/cancel/{job_id}")
async def cancel_job(job_id: str):
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(404, f"Job {job_id} not found")
    _cancelled.add(job_id)
    if job_id in _cancel_events:
        _cancel_events[job_id].set()
    if job.status in ("pending", "running"):
        job.status = "cancelled"
    # Kill the active generator subprocess immediately so inference stops now.
    # _run_generation will catch the resulting exception, see job_id in _cancelled,
    # and return cleanly without setting an error status.
    try:
        gen = generator_registry._generators.get(generator_registry._active_id)
        if gen is not None and hasattr(gen, "_proc") and gen._proc and gen._proc.poll() is None:
            gen._proc.kill()
            gen._loaded = False
            gen._proc = None
    except Exception:
        pass
    return {"cancelled": True}


async def _run_generation(job_id: str, image_bytes: bytes, params: dict, collection: str = "Default") -> None:
    job = _jobs[job_id]
    job.status = "running"

    def progress_cb(pct: int, step: str = "") -> None:
        job.progress = pct
        if step:
            job.step = step

    try:
        loop = asyncio.get_running_loop()

        # Check if the model needs to be loaded BEFORE calling get_active(),
        # because get_active() loads the model in a blocking manner.
        # active_status() is an instantaneous operation (simple dict lookup).
        if not generator_registry.active_status()["loaded"]:
            active = generator_registry.active_status()
            model_name = active['name']
            init_label = f"Downloading {model_name}…" if not active['downloaded'] else f"Loading {model_name}…"
            progress_cb(0, init_label)
            stop_load_evt = threading.Event()
            load_thread = threading.Thread(
                target=smooth_progress,
                args=(progress_cb, 0, 9, init_label, stop_load_evt, 4.0),
                daemon=True,
            )
            load_thread.start()
            try:
                gen = await loop.run_in_executor(None, generator_registry.get_active)
            finally:
                stop_load_evt.set()
        else:
            gen = await loop.run_in_executor(None, generator_registry.get_active)

        if job_id in _cancelled:
            return

        # Direct output to the collection subfolder
        coll_dir = WORKSPACE_DIR / collection
        coll_dir.mkdir(parents=True, exist_ok=True)
        gen.outputs_dir = coll_dir

        cancel_event = _cancel_events.get(job_id)
        import inspect
        generation_input = build_generation_input(image_bytes, params)
        supports_cancel = "cancel_event" in inspect.signature(gen.generate).parameters
        output_path = await loop.run_in_executor(
            None,
            lambda: run_active_generator(gen, generation_input, progress_cb, cancel_event)
                    if supports_cancel
                    else gen.generate(generation_input.shape_subject.bytes, generation_input.params, progress_cb),
        )
        params = generation_input.params

        if job_id in _cancelled:
            return

        validation = validate_generated_glb(output_path) if params.get("require_alpha_texture", True) else None
        if validation is not None:
            if not validation.ok:
                job.status = "error"
                job.progress = 100
                job.step = "GLB validation failed"
                job.output_url = None
                job.color_source = validation.color_source
                job.device_used = params.get("device_preference")
                job.texture_has_alpha = validation.texture_has_alpha
                job.alpha_source = validation.alpha_source
                job.material_alpha_mode = validation.material_alpha_mode
                job.geometry_quality = validation.geometry_quality
                job.geometry_quality_score = validation.geometry_quality_score
                job.geometry_validation = validation.geometry_validation
                job.error = validation.errors[0] if validation.errors else "generated GLB failed alpha validation"
                return
            color_source = validation.color_source
        else:
            color_source = safe_detect_color_source(output_path)
        require_textured_output(params, color_source)
        job.status   = "done"
        job.progress = 100
        job.color_source = color_source
        job.device_used = params.get("device_preference")
        if validation is not None:
            job.texture_has_alpha = validation.texture_has_alpha
            job.alpha_source = validation.alpha_source
            job.material_alpha_mode = validation.material_alpha_mode
            job.geometry_quality = validation.geometry_quality
            job.geometry_quality_score = validation.geometry_quality_score
            job.geometry_validation = validation.geometry_validation
        try:
            rel = output_path.relative_to(WORKSPACE_DIR)
            job.output_url = f"/workspace/{rel.as_posix()}"
        except ValueError:
            job.output_url = f"/workspace/{collection}/{output_path.name}"

    except GenerationCancelled:
        job.status = "cancelled"
    except Exception as exc:
        if job_id in _cancelled:
            return
        tb = traceback.format_exc()
        print(f"[Generation ERROR] {exc}\n{tb}")
        job.status = "error"
        job.error  = tb.strip()
