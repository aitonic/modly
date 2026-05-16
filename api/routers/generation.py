import asyncio
import json
import os
import subprocess
import sys
import threading
import traceback
import uuid
from dataclasses import dataclass
from typing import Dict, Optional
from pathlib import Path
from fastapi import APIRouter, File, Form, UploadFile, HTTPException, BackgroundTasks
from services.generators.base import smooth_progress, GenerationCancelled

import re as _re
from services.generator_registry import generator_registry, WORKSPACE_DIR
from services.apple_silicon import AppleSiliconIncompatible, ensure_apple_silicon_compatible
from services.generation_readiness import generation_service_readiness as generation_service_ready
from services.extension_process import _venv_python
from services.generation_adapter import build_generation_input, run_active_generator
from services.glb_validation import validate_generated_glb
from services.image_preprocessing import normalize_uploaded_image
from services.multi_view_preparation import prepare_multi_view_source_set
from services.multi_view_texture_fusion import annotate_glb_with_texture_evidence, build_texture_evidence_metrics
from services.multi_view_visual_hull import build_visual_hull_mesh, visual_hull_sources_from_prepared_views
from services.multi_view_visual_validation import validate_against_source_views
from services.paint_readiness import require_texture_method_available
from services.view_coverage import validate_view_coverage
from services.visual_validation import validate_rendered_candidate
from schemas.generation import JobStatus

router = APIRouter(tags=["generation"])

_jobs: Dict[str, JobStatus] = {}
_cancelled: set = set()
_cancel_events: Dict[str, threading.Event] = {}

GB = 1024 ** 3
DOCS_ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "docs" / "artifacts"


@dataclass
class CandidateResult:
    output_path: Path
    color_source: str
    geometry_mode: str
    texture_method: str
    validation: Optional[object]
    visual_validation: Optional[object]
    geometry_validation: dict
    geometry_quality_score: float
    candidate_index: int
    candidate_count: int


class CandidateValidationError(RuntimeError):
    def __init__(
        self,
        step: str,
        message: str,
        validation: Optional[object] = None,
        visual_validation: Optional[object] = None,
        color_source: Optional[str] = None,
    ):
        super().__init__(message)
        self.step = step
        self.validation = validation
        self.visual_validation = visual_validation
        self.color_source = color_source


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
    public_generation: bool = True,
) -> dict:
    params = dict(model_params) if isinstance(model_params, dict) else {}
    params["device_preference"] = "mps"
    params["allow_cpu_fallback"] = False
    params["material_fallback_order"] = ["texture", "vertex_color", "material_color"]
    if public_generation:
        params["geometry_mode"] = "reconstruction"
    else:
        params.setdefault("geometry_mode", "reconstruction")
    if params.get("geometry_mode") == "reconstruction":
        params.setdefault("complete_shape_fallback", False)
    else:
        params.setdefault("complete_shape_fallback", True)
    if public_generation:
        params["complete_shape_fallback"] = False
    params.setdefault("validate_source_suitability", False)
    params.setdefault("require_alpha_texture", geometry_mode_from_params(params) != "reconstruction")
    if public_generation:
        params["require_visual_validation"] = True
        params["reconstruction_candidate_count"] = max(3, int(params.get("reconstruction_candidate_count", 3)))
        params["enable_texture"] = True
    else:
        params.setdefault("require_visual_validation", True)
        params.setdefault("reconstruction_candidate_count", 3)
    if params.get("geometry_mode") == "reconstruction":
        params.setdefault("texture_method", "mps_uv_bake")
    else:
        params.setdefault("texture_method", "image_projection")
    if enable_texture is None and "enable_texture" not in params:
        params["enable_texture"] = True
    if texture_resolution is None:
        params["texture_resolution"] = 512
    if remesh is not None:
        params["remesh"] = remesh
    if enable_texture is not None and not public_generation:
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


def geometry_mode_from_params(params: dict) -> str:
    explicit = params.get("geometry_mode")
    if explicit in ("complete_cutout", "cutout_preview", "reconstruction"):
        return explicit
    return "complete_cutout" if params.get("complete_shape_fallback", False) else "reconstruction"


def candidate_count_for_params(params: dict) -> int:
    if geometry_mode_from_params(params) == "cutout_preview":
        return 1
    return max(1, int(params.get("reconstruction_candidate_count", 3)))


def candidate_params(base_params: dict, index: int, count: int) -> dict:
    params = dict(base_params)
    paddings = [0.2, 0.28, 0.35]
    guidance_scales = [5.5, 6.2, 4.8]
    octree_resolutions = [380, 420, 340]
    params["candidate_index"] = index
    params["candidate_count"] = count
    params["seed"] = int(params.get("seed", 1000)) + index
    params["shape_padding_ratio"] = paddings[index % len(paddings)]
    if "guidance_scale" not in base_params:
        params["guidance_scale"] = guidance_scales[index % len(guidance_scales)]
    if "octree_resolution" not in base_params:
        params["octree_resolution"] = octree_resolutions[index % len(octree_resolutions)]
    return params


def require_textured_output(params: dict, color_source: str) -> None:
    if params.get("enable_texture") and color_source != "texture":
        raise RuntimeError(
            "Texture generation did not produce a textured GLB. "
            f"Detected color_source={color_source!r}."
        )


def require_texture_confidence(params: dict, geometry_validation: dict) -> None:
    if params.get("texture_method") != "mps_uv_bake":
        return
    if params.get("multi_view_strategy") == "candidate_selection":
        return
    filled = geometry_validation.get("texture_filled_coverage")
    low_confidence = geometry_validation.get("texture_low_confidence_coverage")
    if filled is not None and float(filled) > 0.70:
        raise RuntimeError("mps_uv_bake filled too much of the texture atlas")
    if low_confidence is not None and float(low_confidence) > 0.70:
        raise RuntimeError("mps_uv_bake texture confidence is too low")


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


def validation_diagnostics(validation: Optional[object], visual_validation: Optional[object]) -> dict:
    diagnostics = {}
    if validation is not None:
        diagnostics.update(validation.geometry_validation)
    if visual_validation is not None:
        diagnostics.update(visual_validation.to_geometry_validation())
    return diagnostics


def _is_meaningful_uniform_color(rgb) -> bool:
    values = [int(v) for v in rgb]
    if values in ([255, 255, 255], [102, 102, 102]):
        return False
    return len(set(values)) > 1


def source_alpha_mask(matted_png_bytes: bytes):
    import io
    from PIL import Image

    return Image.open(io.BytesIO(matted_png_bytes)).convert("RGBA").getchannel("A")


def source_rgba_image(matted_png_bytes: bytes):
    import io
    from PIL import Image

    return Image.open(io.BytesIO(matted_png_bytes)).convert("RGBA")


def parse_source_view_labels(raw: Optional[str], count: int) -> list[Optional[str]]:
    if raw is None or raw.strip() == "":
        return [None] * count
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        parsed = [part.strip() or None for part in raw.split(",")]
    if not isinstance(parsed, list):
        raise HTTPException(400, "view_labels must be a JSON array or comma-separated list")
    if len(parsed) != count:
        raise HTTPException(400, "view_labels must match images[] length")
    labels = []
    allowed = {"front", "left", "right", "back", "three_quarter"}
    for label in parsed:
        if label is None or label == "":
            labels.append(None)
            continue
        if not isinstance(label, str):
            raise HTTPException(400, "view_labels entries must be strings")
        value = label.strip()
        if value not in allowed:
            raise HTTPException(400, f"invalid view label: {value}")
        labels.append(value)
    return labels


async def normalize_source_view_uploads(images: list[UploadFile]) -> tuple[list[bytes], list[Optional[str]]]:
    normalized_images = []
    filenames = []
    for index, upload in enumerate(images):
        if not upload.content_type or not upload.content_type.startswith("image/"):
            raise HTTPException(400, "Each images[] file must be image/*")
        try:
            normalized = normalize_uploaded_image(await upload.read())
        except ValueError as exc:
            raise HTTPException(400, f"images[{index}] is not a valid image") from exc
        normalized_images.append(normalized.bytes)
        filenames.append(upload.filename)
    return normalized_images, filenames


async def _run_multi_view_generation(
    job_id: str,
    prepared_views: list,
    params: dict,
    collection: str = "Default",
) -> None:
    job = _jobs[job_id]
    if job.view_coverage_quality == "fail":
        job.status = "error"
        job.progress = 100
        job.step = "View coverage validation failed"
        job.output_url = None
        job.geometry_quality = "fail"
        job.reconstruction_method = "multi_view_reconstruction"
        job.multi_view_strategy = "candidate_selection"
        job.error = job.view_coverage_errors[0] if job.view_coverage_errors else "view coverage validation failed"
        return

    job.status = "running"
    job.reconstruction_method = "multi_view_reconstruction"
    job.multi_view_strategy = "candidate_selection"

    def progress_cb(pct: int, step: str = "") -> None:
        job.progress = pct
        if step:
            job.step = step

    try:
        loop = asyncio.get_running_loop()
        if not generator_registry.active_status()["loaded"]:
            active = generator_registry.active_status()
            model_name = active["name"]
            progress_cb(0, f"Loading {model_name}…")
            gen = await loop.run_in_executor(None, generator_registry.get_active)
        else:
            gen = await loop.run_in_executor(None, generator_registry.get_active)

        if job_id in _cancelled:
            return

        coll_dir = WORKSPACE_DIR / collection
        coll_dir.mkdir(parents=True, exist_ok=True)
        gen.outputs_dir = coll_dir

        cancel_event = _cancel_events.get(job_id)
        import inspect
        supports_cancel = "cancel_event" in inspect.signature(gen.generate).parameters
        accepted_views = [view for view in prepared_views if view.accepted and view.prepared_bytes]
        base_texture_metrics = build_texture_evidence_metrics(accepted_views)
        job.geometry_validation = {
            **(job.geometry_validation or {}),
            "multi_view_texture_evidence": base_texture_metrics,
        }
        failures = []
        candidate_diagnostics = []
        selected = None
        last_candidate_error = None
        total = len(accepted_views)
        if _allow_visual_hull_preview(params) and _has_canonical_visual_hull_views(accepted_views):
            progress_cb(70, "Building multi-view visual hull…")
            selected = _build_visual_hull_candidate(coll_dir, total, accepted_views)
            candidate_diagnostics.append({
                "candidate_index": selected.candidate_index,
                "source_view_index": None,
                "source_view_label": "multi_view_visual_hull",
                "ok": True,
                "evidence_dir": None,
                "score": selected.geometry_quality_score,
                "geometry_validation": dict(selected.geometry_validation),
            })
        else:
            for candidate_index, view in enumerate(accepted_views):
                if job_id in _cancelled:
                    return
                view_params = dict(params)
                view_params["reconstruction_method"] = "multi_view_reconstruction"
                view_params["multi_view_strategy"] = "candidate_selection"
                view_params["source_view_index"] = view.index
                evidence_dir = DOCS_ARTIFACTS_DIR / "generation-visual-evidence" / job_id / f"source-view-{view.index}"
                try:
                    candidate = await _generate_and_validate_candidate(
                        loop=loop,
                        gen=gen,
                        image_bytes=view.prepared_bytes,
                        params=candidate_params(view_params, candidate_index, total),
                        progress_cb=progress_cb,
                        cancel_event=cancel_event,
                        supports_cancel=supports_cancel,
                        candidate_index=candidate_index,
                        candidate_count=total,
                        evidence_dir=evidence_dir,
                    )
                except CandidateValidationError as exc:
                    last_candidate_error = exc
                    failures.append(str(exc))
                    candidate_diagnostics.append({
                        "candidate_index": candidate_index,
                        "source_view_index": view.index,
                        "source_view_label": view.label,
                        "ok": False,
                        "evidence_dir": str(evidence_dir),
                        "step": exc.step,
                        "error": str(exc),
                        "geometry_validation": validation_diagnostics(exc.validation, exc.visual_validation),
                    })
                    continue
                except Exception as exc:
                    failures.append(str(exc))
                    candidate_diagnostics.append({
                        "candidate_index": candidate_index,
                        "source_view_index": view.index,
                        "source_view_label": view.label,
                        "ok": False,
                        "evidence_dir": str(evidence_dir),
                        "step": "Generation failed",
                        "error": str(exc),
                        "geometry_validation": {},
                    })
                    continue
                candidate.geometry_validation["source_view_index"] = view.index
                candidate.geometry_validation["source_view_label"] = view.label
                candidate_diagnostics.append({
                    "candidate_index": candidate_index,
                    "source_view_index": view.index,
                    "source_view_label": view.label,
                    "ok": True,
                    "evidence_dir": str(evidence_dir),
                    "score": candidate.geometry_quality_score,
                    "geometry_validation": dict(candidate.geometry_validation),
                })
                if selected is None or candidate.geometry_quality_score > selected.geometry_quality_score:
                    selected = candidate

        if selected is None:
            if _allow_visual_hull_preview(params) and _can_use_visual_hull_fallback(failures):
                try:
                    progress_cb(80, "Building multi-view visual hull…")
                    selected = _build_visual_hull_candidate(coll_dir, total, accepted_views)
                    candidate_diagnostics.append({
                        "candidate_index": selected.candidate_index,
                        "source_view_index": None,
                        "source_view_label": "multi_view_visual_hull",
                        "ok": True,
                        "evidence_dir": None,
                        "score": selected.geometry_quality_score,
                        "geometry_validation": dict(selected.geometry_validation),
                    })
                except Exception as exc:
                    failures.append(str(exc))

        if selected is None:
            job.status = "error"
            job.progress = 100
            job.step = last_candidate_error.step if last_candidate_error is not None else "Multi-view candidate selection failed"
            job.output_url = None
            job.device_used = params.get("device_preference")
            job.geometry_mode = geometry_mode_from_params(params)
            job.texture_method = params.get("texture_method")
            job.geometry_quality = "fail"
            job.geometry_quality_score = 0.0
            job.geometry_validation = {
                **(job.geometry_validation or {}),
                "candidate_count": total,
                "selected_candidate_index": None,
                "candidate_errors": failures,
                "candidate_diagnostics": candidate_diagnostics,
            }
            job.error = failures[0] if failures else "multi-view candidate selection failed"
            return

        job.status = "done"
        job.progress = 100
        job.step = "Done"
        job.color_source = selected.color_source
        job.device_used = params.get("device_preference")
        job.geometry_mode = selected.geometry_mode
        job.texture_method = selected.texture_method
        if selected.geometry_validation.get("multi_view_geometry_fallback") == "visual_hull":
            job.multi_view_strategy = "visual_hull_fallback"
        if selected.validation is not None:
            job.texture_has_alpha = selected.validation.texture_has_alpha
            job.alpha_source = selected.validation.alpha_source
            job.material_alpha_mode = selected.validation.material_alpha_mode
        job.geometry_quality = "pass"
        job.geometry_quality_score = selected.geometry_quality_score
        if params.get("texture_method") == "mps_uv_bake":
            try:
                progress_cb(82, "Fusing multi-view texture…")
                _rebake_candidate_with_multi_view_texture(
                    selected,
                    accepted_views,
                    int(params.get("texture_resolution", 512)),
                )
                require_texture_confidence(
                    {"texture_method": "mps_uv_bake"},
                    selected.geometry_validation,
                )
            except Exception as exc:
                job.status = "error"
                job.progress = 100
                job.step = "Multi-view texture fusion failed"
                job.output_url = None
                job.geometry_quality = "fail"
                job.geometry_quality_score = 0.0
                job.geometry_validation = {
                    **(job.geometry_validation or {}),
                    **dict(selected.geometry_validation),
                    "candidate_diagnostics": candidate_diagnostics,
                }
                job.error = str(exc)
                return
        selected_source_view_index = selected.geometry_validation.get("source_view_index")
        texture_metrics = build_texture_evidence_metrics(accepted_views, selected_source_view_index)
        if selected.geometry_validation.get("texture_fusion_strategy") == "multi_view_projection":
            texture_metrics.update({
                "texture_fusion_strategy": "multi_view_projection",
                "texture_observed_coverage": selected.geometry_validation.get("texture_observed_coverage", 0.0),
                "texture_fused_coverage": selected.geometry_validation.get("texture_observed_coverage", 0.0),
                "texture_filled_coverage": selected.geometry_validation.get("texture_filled_coverage", 1.0),
                "per_view_texture_contribution": selected.geometry_validation.get("per_view_texture_contribution", []),
            })
        annotate_glb_with_texture_evidence(selected.output_path, texture_metrics)
        multi_view_visual = validate_against_source_views(
            selected.output_path,
            accepted_views,
            DOCS_ARTIFACTS_DIR / "generation-visual-evidence" / job_id / "multi-view-selected",
            geometry_mode=selected.geometry_mode,
        )
        if not multi_view_visual.ok:
            job.status = "error"
            job.progress = 100
            job.step = "Multi-view visual validation failed"
            job.output_url = None
            job.geometry_quality = "fail"
            job.geometry_quality_score = 0.0
            job.geometry_validation = {
                **(job.geometry_validation or {}),
                **dict(selected.geometry_validation),
                "candidate_diagnostics": candidate_diagnostics,
                "multi_view_texture_evidence": texture_metrics,
                **multi_view_visual.metrics,
            }
            job.error = multi_view_visual.errors[0]
            return
        job.geometry_validation = {
            **(job.geometry_validation or {}),
            **dict(selected.geometry_validation),
            "candidate_diagnostics": candidate_diagnostics,
            "multi_view_texture_evidence": texture_metrics,
            **multi_view_visual.metrics,
        }
        try:
            rel = selected.output_path.relative_to(WORKSPACE_DIR)
            job.output_url = f"/workspace/{rel.as_posix()}"
        except ValueError:
            job.output_url = f"/workspace/{collection}/{selected.output_path.name}"
    except GenerationCancelled:
        job.status = "cancelled"
    except Exception as exc:
        if job_id in _cancelled:
            return
        tb = traceback.format_exc()
        print(f"[MultiView Generation ERROR] {exc}\n{tb}")
        job.status = "error"
        job.progress = 100
        job.step = "Multi-view generation failed"
        job.output_url = None
        job.geometry_quality = "fail"
        job.error = tb.strip()


async def _run_multi_view_generation_not_implemented(job_id: str) -> None:
    job = _jobs[job_id]
    job.status = "error"
    job.progress = 100
    job.output_url = None
    job.geometry_quality = "fail"
    job.view_coverage_quality = job.view_coverage_quality or "not_evaluated"
    job.view_coverage_errors = job.view_coverage_errors or []
    job.reconstruction_method = "multi_view_reconstruction"
    if job.view_coverage_quality == "fail":
        job.step = "View coverage validation failed"
        job.error = job.view_coverage_errors[0] if job.view_coverage_errors else "view coverage validation failed"
        return
    job.step = "Multi-view reconstruction unavailable"
    job.multi_view_strategy = "unavailable"
    job.error = "multi-view reconstruction is not implemented yet"


@router.post("/from-image")
async def generate_from_image(
    background_tasks: BackgroundTasks,
    image: Optional[UploadFile] = File(None),
    images: Optional[list[UploadFile]] = File(None),
    view_labels: Optional[str] = Form(None),
    model_id: Optional[str] = Form(None),
    collection: str = Form("Default"),
    remesh: str = Form("quad"),
    enable_texture: Optional[bool] = Form(None),
    texture_resolution: Optional[int] = Form(None),
    params: str = Form("{}"),
):
    if image is not None and images:
        raise HTTPException(400, "Submit either image or images[], not both")
    if image is None and not images:
        raise HTTPException(400, "Submit image or images[]")
    if image is not None and (not image.content_type or not image.content_type.startswith("image/")):
        raise HTTPException(400, "File must be an image")
    if images and (len(images) < 2 or len(images) > 6):
        raise HTTPException(400, "images[] must contain 2-6 files")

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

    job_id = str(uuid.uuid4())
    full_params = build_generation_params_for_memory(
        build_generation_params(
            remesh,
            enable_texture,
            texture_resolution,
            model_params,
            public_generation=model_id is None,
        ),
        available_memory_bytes(),
    )
    try:
        require_texture_method_available(
            str(full_params.get("texture_method", "image_projection")),
            target_model_id,
            manifest,
        )
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))

    if images:
        labels = parse_source_view_labels(view_labels, len(images))
        normalized_images, filenames = await normalize_source_view_uploads(images)
        source_artifacts_dir = DOCS_ARTIFACTS_DIR / "multi-view-source-prep" / job_id
        prepared_views = prepare_multi_view_source_set(
            normalized_images,
            labels,
            filenames=filenames,
            artifacts_dir=source_artifacts_dir,
            padding_ratio=float(model_params.get("shape_padding_ratio", 0.2)),
        )
        source_views = [view.to_status() for view in prepared_views]
        accepted_count = sum(1 for view in prepared_views if view.accepted)
        view_coverage = validate_view_coverage(prepared_views)
        job = JobStatus(
            job_id=job_id,
            status="pending",
            progress=0,
            input_mode="multi_view",
            source_view_count=len(prepared_views),
            accepted_source_view_count=accepted_count,
            source_views=source_views,
            view_coverage_quality=view_coverage.quality,
            view_coverage_errors=view_coverage.errors,
            reconstruction_method="multi_view_reconstruction",
            multi_view_strategy="candidate_selection",
            geometry_validation={"view_coverage": view_coverage.metrics},
        )
        _jobs[job_id] = job
        _cancel_events[job_id] = threading.Event()
        background_tasks.add_task(_run_multi_view_generation, job_id, prepared_views, full_params, collection)
        return {"job_id": job_id}

    image_bytes = await image.read()
    try:
        normalized_image = normalize_uploaded_image(image_bytes)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    job = JobStatus(job_id=job_id, status="pending", progress=0, input_mode="single_image")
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


def _rebake_candidate_with_multi_view_texture(
    selected: CandidateResult,
    accepted_views: list,
    texture_resolution: int,
) -> None:
    source_items = []
    work_dir = DOCS_ARTIFACTS_DIR / "multi-view-texture-rebake" / selected.output_path.stem
    work_dir.mkdir(parents=True, exist_ok=True)
    for view in accepted_views:
        if not (view.accepted and view.prepared_bytes and view.label):
            continue
        image_path = work_dir / f"source-view-{view.index}.png"
        image_path.write_bytes(view.prepared_bytes)
        source_items.append({
            "index": view.index,
            "label": view.label,
            "image_path": str(image_path),
        })
    if len(source_items) < 2:
        raise RuntimeError("multi-view texture fusion needs at least two labeled source views")

    sources_json = work_dir / "sources.json"
    sources_json.write_text(json.dumps(source_items), encoding="utf-8")
    python = _texture_rebake_python()
    env = dict(os.environ)
    api_dir = Path(__file__).resolve().parents[1]
    env["PYTHONPATH"] = str(api_dir)
    completed = subprocess.run(
        [
            python,
            "-m",
            "services.multi_view_rebake_cli",
            "--glb",
            str(selected.output_path),
            "--sources-json",
            str(sources_json),
            "--resolution",
            str(texture_resolution),
        ],
        cwd=str(api_dir.parent),
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or completed.stdout).strip())

    validation = validate_generated_glb(selected.output_path, require_alpha_texture=False)
    if not validation.ok:
        raise RuntimeError(validation.errors[0] if validation.errors else "multi-view rebaked GLB failed validation")

    selected.validation = validation
    selected.color_source = validation.color_source
    selected.texture_method = "mps_uv_bake"
    selected.geometry_validation.update(validation.geometry_validation)
    selected.geometry_validation["texture_fusion_strategy"] = "multi_view_projection"


def _can_use_visual_hull_fallback(failures: list[str]) -> bool:
    return bool(failures) and all(
        "sheet-like" in failure or "visually incomplete" in failure
        for failure in failures
    )


def _has_canonical_visual_hull_views(accepted_views: list) -> bool:
    labels = {getattr(view, "label", None) for view in accepted_views if getattr(view, "prepared_bytes", None)}
    return (
        len(labels.intersection({"front", "back", "left", "right"})) >= 3
        and bool(labels.intersection({"front", "back"}))
        and bool(labels.intersection({"left", "right"}))
    )


def _allow_visual_hull_preview(params: dict) -> bool:
    return bool(params.get("allow_visual_hull_preview", False))


def _build_visual_hull_candidate(coll_dir: Path, candidate_count: int, accepted_views: list) -> CandidateResult:
    import trimesh

    output_path = coll_dir / f"{uuid.uuid4().hex[:8]}_multi_view_visual_hull.glb"
    mesh = build_visual_hull_mesh(visual_hull_sources_from_prepared_views(accepted_views))
    mesh.metadata["reconstruction_method"] = "multi_view_reconstruction"
    mesh.metadata["multi_view_strategy"] = "visual_hull_fallback"
    output_path.write_bytes(trimesh.exchange.gltf.export_glb(mesh, include_normals=True))
    visual = validate_rendered_candidate(
        output_path,
        evidence_dir=DOCS_ARTIFACTS_DIR / "generation-visual-evidence" / output_path.stem / "visual-hull",
        geometry_mode="reconstruction",
    )
    if not visual.ok:
        raise RuntimeError(visual.errors[0] if visual.errors else "multi-view visual hull failed validation")
    geometry_validation = visual.to_geometry_validation()
    geometry_validation["candidate_count"] = candidate_count
    geometry_validation["selected_candidate_index"] = -1
    geometry_validation["multi_view_geometry_fallback"] = "visual_hull"
    return CandidateResult(
        output_path=output_path,
        color_source="none",
        geometry_mode="reconstruction",
        texture_method="mps_uv_bake",
        validation=None,
        visual_validation=visual,
        geometry_validation=geometry_validation,
        geometry_quality_score=visual.score,
        candidate_index=-1,
        candidate_count=candidate_count,
    )


def _texture_rebake_python() -> str:
    active = generator_registry.active_status()
    manifest = generator_registry.get_manifest(active["id"])
    ext_dir = manifest.get("_ext_dir")
    if ext_dir:
        python = _venv_python(Path(ext_dir))
        if python.exists():
            return str(python)
    return sys.executable


async def _generate_and_validate_candidate(
    *,
    loop,
    gen,
    image_bytes: bytes,
    params: dict,
    progress_cb,
    cancel_event,
    supports_cancel: bool,
    candidate_index: int,
    candidate_count: int,
    evidence_dir: Optional[Path] = None,
) -> CandidateResult:
    generation_input = build_generation_input(image_bytes, params)
    output_path = await loop.run_in_executor(
        None,
        lambda: run_active_generator(gen, generation_input, progress_cb, cancel_event)
                if supports_cancel
                else gen.generate(generation_input.shape_subject.bytes, generation_input.params, progress_cb),
    )
    final_params = generation_input.params
    geometry_mode = geometry_mode_from_params(final_params)
    validation = None
    if (
        final_params.get("enable_texture", False)
        or final_params.get("require_alpha_texture", False)
        or final_params.get("require_visual_validation", False)
    ):
        validation = validate_generated_glb(
            output_path,
            require_alpha_texture=final_params.get("require_alpha_texture", True),
        )
    if validation is not None and not validation.ok:
        raise CandidateValidationError(
            "GLB validation failed",
            validation.errors[0] if validation.errors else "generated GLB failed alpha validation",
            validation=validation,
            color_source=validation.color_source,
        )

    color_source = validation.color_source if validation is not None else safe_detect_color_source(output_path)
    try:
        require_textured_output(final_params, color_source)
    except RuntimeError as exc:
        raise CandidateValidationError(
            "Texture validation failed",
            str(exc),
            validation=validation,
            color_source=color_source,
        ) from exc

    visual_validation = None
    geometry_validation = {}
    if validation is not None:
        geometry_validation.update(validation.geometry_validation)
        try:
            require_texture_confidence(final_params, geometry_validation)
        except RuntimeError as exc:
            raise CandidateValidationError(
                "Texture confidence validation failed",
                str(exc),
                validation=validation,
                color_source=color_source,
            ) from exc
    if final_params.get("require_visual_validation", True):
        visual_validation = validate_rendered_candidate(
            output_path,
            source_mask=source_alpha_mask(generation_input.shape_subject.bytes),
            source_image=source_rgba_image(generation_input.shape_subject.bytes),
            evidence_dir=evidence_dir,
            geometry_mode=geometry_mode,
        )
        geometry_validation.update(visual_validation.to_geometry_validation())
        if not visual_validation.ok:
            raise CandidateValidationError(
                "Geometry visual validation failed",
                visual_validation.errors[0] if visual_validation.errors else "generated model is visually incomplete",
                validation=validation,
                visual_validation=visual_validation,
                color_source=color_source,
            )

    geometry_validation["candidate_count"] = candidate_count
    geometry_validation["selected_candidate_index"] = candidate_index
    score = visual_validation.score if visual_validation is not None else (
        validation.geometry_quality_score if validation is not None else 0.0
    )
    return CandidateResult(
        output_path=output_path,
        color_source=color_source,
        geometry_mode=geometry_mode,
        texture_method=str(final_params.get("texture_method", "image_projection")),
        validation=validation,
        visual_validation=visual_validation,
        geometry_validation=geometry_validation,
        geometry_quality_score=score,
        candidate_index=candidate_index,
        candidate_count=candidate_count,
    )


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
        supports_cancel = "cancel_event" in inspect.signature(gen.generate).parameters
        geometry_mode = geometry_mode_from_params(params)
        count = candidate_count_for_params(params)
        failures = []
        candidate_diagnostics = []
        last_candidate_error = None
        selected = None
        for index in range(count):
            if job_id in _cancelled:
                return
            evidence_dir = DOCS_ARTIFACTS_DIR / "generation-visual-evidence" / job_id / f"candidate-{index}"
            try:
                candidate = await _generate_and_validate_candidate(
                    loop=loop,
                    gen=gen,
                    image_bytes=image_bytes,
                    params=candidate_params(params, index, count),
                    progress_cb=progress_cb,
                    cancel_event=cancel_event,
                    supports_cancel=supports_cancel,
                    candidate_index=index,
                    candidate_count=count,
                    evidence_dir=evidence_dir,
                )
            except CandidateValidationError as exc:
                last_candidate_error = exc
                failures.append(str(exc))
                candidate_diagnostics.append({
                    "candidate_index": index,
                    "ok": False,
                    "evidence_dir": str(evidence_dir),
                    "step": exc.step,
                    "error": str(exc),
                    "geometry_validation": validation_diagnostics(exc.validation, exc.visual_validation),
                })
                continue
            except Exception as exc:
                if "source photo is unsuitable" in str(exc):
                    raise
                failures.append(str(exc))
                candidate_diagnostics.append({
                    "candidate_index": index,
                    "ok": False,
                    "evidence_dir": str(evidence_dir),
                    "step": "Generation failed",
                    "error": str(exc),
                    "geometry_validation": {},
                })
                continue
            candidate_diagnostics.append({
                "candidate_index": index,
                "ok": True,
                "evidence_dir": str(evidence_dir),
                "score": candidate.geometry_quality_score,
                "geometry_validation": dict(candidate.geometry_validation),
            })
            if selected is None or candidate.geometry_quality_score > selected.geometry_quality_score:
                selected = candidate

        if job_id in _cancelled:
            return

        if selected is None:
            job.status = "error"
            job.progress = 100
            job.step = last_candidate_error.step if last_candidate_error is not None else "Geometry visual validation failed"
            job.output_url = None
            job.color_source = last_candidate_error.color_source if last_candidate_error is not None else None
            job.device_used = params.get("device_preference")
            job.geometry_mode = geometry_mode
            job.texture_method = params.get("texture_method")
            if last_candidate_error is not None and last_candidate_error.validation is not None:
                job.texture_has_alpha = last_candidate_error.validation.texture_has_alpha
                job.alpha_source = last_candidate_error.validation.alpha_source
                job.material_alpha_mode = last_candidate_error.validation.material_alpha_mode
            job.geometry_quality = "fail" if job.step == "Geometry visual validation failed" else (
                last_candidate_error.validation.geometry_quality
                if last_candidate_error is not None and last_candidate_error.validation is not None
                else "fail"
            )
            job.geometry_quality_score = 0.0
            job.geometry_validation = {
                "candidate_count": count,
                "selected_candidate_index": None,
                "candidate_errors": failures,
                "candidate_diagnostics": candidate_diagnostics,
            }
            if last_candidate_error is not None and last_candidate_error.validation is not None:
                job.geometry_validation.update(last_candidate_error.validation.geometry_validation)
            if last_candidate_error is not None and last_candidate_error.visual_validation is not None:
                job.geometry_validation.update(last_candidate_error.visual_validation.to_geometry_validation())
            job.error = failures[0] if failures else "generated model is visually incomplete"
            return

        job.status   = "done"
        job.progress = 100
        job.color_source = selected.color_source
        job.device_used = params.get("device_preference")
        job.geometry_mode = selected.geometry_mode
        job.texture_method = selected.texture_method
        if selected.validation is not None:
            job.texture_has_alpha = selected.validation.texture_has_alpha
            job.alpha_source = selected.validation.alpha_source
            job.material_alpha_mode = selected.validation.material_alpha_mode
        job.geometry_validation = dict(selected.geometry_validation)
        job.geometry_validation["candidate_diagnostics"] = candidate_diagnostics
        if selected.visual_validation is not None:
            job.geometry_quality = "pass"
            job.geometry_quality_score = selected.visual_validation.score
        elif selected.validation is not None:
            job.geometry_quality = selected.validation.geometry_quality
            job.geometry_quality_score = selected.validation.geometry_quality_score
        try:
            rel = selected.output_path.relative_to(WORKSPACE_DIR)
            job.output_url = f"/workspace/{rel.as_posix()}"
        except ValueError:
            job.output_url = f"/workspace/{collection}/{selected.output_path.name}"

    except GenerationCancelled:
        job.status = "cancelled"
    except Exception as exc:
        if job_id in _cancelled:
            return
        if "source photo is unsuitable" in str(exc):
            job.status = "error"
            job.progress = 100
            job.step = "Source photo suitability failed"
            job.output_url = None
            job.device_used = params.get("device_preference")
            job.geometry_mode = geometry_mode_from_params(params)
            job.error = "这张照片不适合生成完整 3D。请使用宠物全身、无遮挡、背景简单的照片。"
            return
        tb = traceback.format_exc()
        print(f"[Generation ERROR] {exc}\n{tb}")
        job.status = "error"
        job.error  = tb.strip()
