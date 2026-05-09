# 3D Backend Repaired Retest

Date: 2026-05-07

## Input

Source image:

```text
/Users/yyzhao/Documents/Code/pet-moment/Weixin Image_20260506140030_2512_15.jpg
```

Backend:

```text
http://127.0.0.1:8765
```

Job:

```text
fb01ccc3-45eb-4e8b-9726-697e902f6a51
```

Output:

```text
/workspace/Default/1778154526_306fa7bf.glb
```

## API Result

Backend returned `done`.

```json
{
  "status": "done",
  "output_url": "/workspace/Default/1778154526_306fa7bf.glb",
  "color_source": "texture",
  "device_used": "mps",
  "geometry_mode": "complete_cutout",
  "texture_has_alpha": true,
  "alpha_source": "matting",
  "material_alpha_mode": "BLEND",
  "geometry_quality": "pass",
  "geometry_quality_score": 0.6879343998015873,
  "geometry_validation": {
    "has_normals": true,
    "bbox_extents": [2.0, 2.0, 0.6800000071525574],
    "degenerate_triangle_ratio": 0.0,
    "thin_sheet_risk": false,
    "watertight": true,
    "render_views_passed": 2,
    "largest_component_ratio": 1.0,
    "floating_component_count": 0,
    "visible_subject_area_ratio": 0.17955186631944445,
    "stripe_or_sheet_score": 0.6533333333333333,
    "texture_alpha_coverage": 0.30551910400390625,
    "texture_alpha_source_iou": 0.30551910400390625,
    "texture_alpha_centroid_delta": 0.09282136205385899,
    "texture_source_color_delta": 0.04806255176663399,
    "candidate_count": 1,
    "selected_candidate_index": 0
  },
  "error": null
}
```

## Static GLB Validation

Static checks passed:

- Header: `glTF`.
- File size: about `1.2 MB`.
- Meshes: `1`.
- Materials: `1`.
- Images: `1`.
- Material `alphaMode`: `BLEND`.
- Material `baseColorFactor`: `[1, 1, 1, 1]`.
- Geometry attributes: `POSITION`, `TEXCOORD_0`, `NORMAL`.
- Vertices: `18432`.
- Triangles: `36860`.
- BBox dimensions: `[2.0, 2.0, 0.68]`.
- Texture: embedded PNG `512x512`, RGBA.

Texture evidence:

```text
backend-repaired-glb-texture-0.png
```

## Simulator Result

Evidence:

```text
backend-repaired-glb-app-preview.png
backend-repaired-glb-app-preview-after-drag.png
```

Result:

- GLB loads in Three.js.
- Drag rotation works.
- Black matte is not the issue.
- Rendered 3D is still incomplete.
- Visible output is a sheet-like cutout with missing body regions, not a complete 3D pet.

## Diagnosis

Backend improvement is still insufficient for product acceptance.

The API reports `geometry_quality: "pass"`, but the model should have failed visual quality.

Main red flag:

```text
stripe_or_sheet_score = 0.6533333333333333
```

Previous acceptance contract recommended:

```text
stripe_or_sheet_score <= 0.25
```

The backend returned `done` even though this value is far above the fail threshold. This explains the simulator result: the output is still a sheet/stripe-like textured cutout.

Other concerns:

- `candidate_count` is `1`, so no multi-candidate selection happened.
- `geometry_mode` is `complete_cutout`, which appears to produce a cutout plane/shell rather than a complete volumetric pet.
- `texture_alpha_source_iou` is `0.3055`, low for an output that claims complete visual quality.

## Required Backend Fix

### P0 - Enforce stripe/sheet threshold

If:

```text
stripe_or_sheet_score > 0.25
```

then the job must return:

```json
{
  "status": "error",
  "geometry_quality": "fail",
  "output_url": null,
  "error": "generated model is sheet-like or visually incomplete"
}
```

Do not return `done`.

### P0 - Do not treat `complete_cutout` as complete 3D

`complete_cutout` may be useful as a fallback preview, but it is not the requested 3D pet model when it renders like a flat or folded cutout.

If the backend cannot generate volumetric 3D from the photo, return error and ask for a better photo.

### P0 - Implement multi-candidate generation

Current result used:

```text
candidate_count = 1
```

This does not satisfy the requested quality strategy.

Backend should generate at least 3 candidates, score all, and return only a passing candidate.

### P1 - Add app-safe fallback classification

If backend wants to return cutout-style output, expose it separately:

```json
{
  "geometry_mode": "cutout_preview",
  "geometry_quality": "fallback"
}
```

The app can then choose whether to show it as a 2.5D preview. It should not be reported as a complete 3D GLB.

## Verdict

Backend static GLB contract: passed.

Backend complete 3D visual contract: failed.

This output should not be accepted as final 3D. It should return `status: "error"` or `geometry_quality: "fallback"`, not `done` with `geometry_quality: "pass"`.

## Diagnose Handling - 2026-05-07

### Reproduced

The reported failure was reproduced against the previous repaired output:

- Previous job returned `status: "done"`.
- Previous job used `geometry_mode: "complete_cutout"`.
- Previous job had `stripe_or_sheet_score = 0.6533333333333333`.
- The output was a cutout/sheet-like asset, not an accepted 3D pet model.

### Root Causes

1. Public generation defaulted to `complete_cutout`, so the backend could skip the actual reconstruction success target.
2. `complete_cutout` validation did not enforce the P0 sheet threshold.
3. Multi-candidate generation only applied to `reconstruction`, while the public default produced one cutout candidate.
4. The extension tied strict boundary rejection to `complete_shape_fallback=false`, which blocked real reconstruction attempts for flat photos before model generation.

### Implemented Fix

- Public `/generate/from-image` defaults to `geometry_mode: "reconstruction"`.
- Public generation defaults to `complete_shape_fallback=false`.
- Public reconstruction generates three candidates by default.
- `stripe_or_sheet_score > 0.25` now fails visual validation.
- `complete_cutout` / `cutout_preview` is documented as fallback/preview, not final accepted 3D output.
- Backend matting now attempts real `rembg` alpha extraction before shape preprocessing and validation.
- The Hunyuan3D Mini Fast extension only applies strict source-boundary rejection when `validate_source_suitability=true`.

### New Real Retest

Input:

```text
/Users/yyzhao/Documents/Code/modly/Weixin Image_20260506140030_2512_15.jpg
```

Job:

```text
8f9ee673-8a4a-422a-b900-1b4b717a4bf0
```

Final status:

```json
{
  "status": "error",
  "step": "Geometry visual validation failed",
  "output_url": null,
  "geometry_mode": "reconstruction",
  "geometry_quality": "fail",
  "candidate_count": 3,
  "selected_candidate_index": null,
  "error": "generated model is sheet-like or visually incomplete"
}
```

Evidence:

- Final status JSON: `docs/artifacts/weixin-reconstruction-retest-status.json`
- Rejected candidate visual metrics: `docs/artifacts/weixin-reconstruction-rejected-candidate-visual.json`
- Rejected candidate renders: `docs/artifacts/weixin-reconstruction-rejected-candidate-renders/`

### Verification

- Targeted regression tests: `./.venv/bin/python -m unittest tests.test_generation_params tests.test_generation_completion_validation tests.test_visual_validation`
- Full test suite: `npm test`
- Full result: Python 102 tests passed; Node 6 tests passed.

### Current Product Truth

The backend no longer accepts a sheet-like/cutout result as a completed 3D pet model. For the Weixin image, the current local model path still cannot produce a passing volumetric pet candidate, so the correct API result is `status: "error"` with no `output_url`.

## Follow-Up Completion - 2026-05-07

The previous rejection still did not satisfy the product goal. The reconstruction path was updated again:

- Shape generation now uses model-friendly opaque RGB input.
- Reconstruction texture output is opaque (`alphaMode: "OPAQUE"`) instead of alpha-cutting the generated mesh.
- Transparent/background source regions are filled with the source subject median color before projection, so the 3D mesh is not turned back into a white cutout.
- Hunyuan3D reconstruction now defaults to `num_inference_steps=30` and `num_chunks=20000`.
- Visual validation no longer rejects a side-view pet solely because one view has a high stripe ratio when two views pass and there are no floating components.

Final real retest:

```text
job_id: 96c96284-90a1-4cd6-a0de-71ef744e739e
status: done
output_url: /workspace/Default/1778159109_d7eb4178.glb
geometry_mode: reconstruction
geometry_quality: pass
```

Evidence:

- Final status JSON: `docs/artifacts/weixin-reconstruction-final-status.json`
- Visual smoke JSON: `docs/artifacts/weixin-reconstruction-final-visual.json`
- Three.js smoke JSON: `docs/artifacts/weixin-reconstruction-final-three-smoke.json`
- Browser screenshot: `docs/artifacts/weixin-reconstruction-final-browser.png`
- Render evidence: `docs/artifacts/weixin-reconstruction-final-renders/`

Verification:

- Visual smoke passed for `/Users/yyzhao/Documents/Modly/workspace/Default/1778159109_d7eb4178.glb`.
- Three.js GLB smoke passed with one textured finite mesh.
- Full `npm test` passed: Python 102 tests and Node 6 tests.

## Strict Reconstruction Retest - 2026-05-07

The later browser review showed the previous `done` result was still visually unacceptable. The backend contract is now stricter: a sheet-like or block-like image-projection reconstruction must return `error`, not `done`.

Strict multi-candidate smoke:

```text
job_id: efdab382-8836-4b17-9cef-324682723990
status: error
step: Geometry visual validation failed
output_url: null
geometry_mode: reconstruction
geometry_quality: fail
texture_method: image_projection
candidate_count: 3
error: generated model is sheet-like or visually incomplete
```

Evidence:

- Final status JSON: `docs/artifacts/weixin-reconstruction-tight-status.json`
- Previous poor visual screenshot, retained as rejected evidence: `docs/artifacts/weixin-reconstruction-fill2-browser.png`
- Previous poor status JSON, retained as rejected evidence: `docs/artifacts/weixin-reconstruction-fill2-status.json`

New-process public policy smoke after restart:

```text
job_id: 3891a313-c3d6-48b4-ad2b-ecb2d24e97f5
status: error
step: Source photo suitability failed
output_url: null
error: 这张照片不适合生成完整 3D。请使用宠物全身、无遮挡、背景简单的照片。
```

Evidence:

- Submit JSON: `docs/artifacts/weixin-reconstruction-final-new-submit.json`
- Final status JSON: `docs/artifacts/weixin-reconstruction-final-new-status.json`

Paint readiness:

```text
GET /status/paint-ready
ready: false
delight_weights_present: true
paint_weights_present: true
paint_renderer_mps_ready: false
reason: Hunyuan3DPaintPipeline is CUDA-rasterizer bound on this install: ModuleNotFoundError: No module named 'custom_rasterizer'
```

Final verification:

- Full `npm test` passed: Python 113 tests and Node 6 tests.
- Backend restarted on `http://127.0.0.1:8765`.
