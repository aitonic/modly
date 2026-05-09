# 3D Backend Optimized Retest

Date: 2026-05-06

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
939b5725-356b-4179-95d3-c71742e80b32
```

Output:

```text
/workspace/Default/1778077120_23e5b444.glb
```

## API Result

The backend returned `done`.

```json
{
  "status": "done",
  "progress": 100,
  "step": "Done",
  "output_url": "/workspace/Default/1778077120_23e5b444.glb",
  "color_source": "texture",
  "device_used": "mps",
  "texture_has_alpha": true,
  "alpha_source": "matting",
  "material_alpha_mode": "BLEND",
  "geometry_quality": "pass",
  "geometry_quality_score": 1.0,
  "geometry_validation": {
    "has_normals": true,
    "bbox_extents": [2.0, 2.0, 0.6800000071525574],
    "degenerate_triangle_ratio": 0.0,
    "thin_sheet_risk": false,
    "watertight": true
  },
  "error": null
}
```

## GLB Static Validation

Static checks passed:

- Header: `glTF`.
- File size: about `1.2 MB`.
- Meshes: `1`.
- Materials: `1`.
- Images: `1`.
- Material `alphaMode`: `BLEND`.
- Material `baseColorFactor`: `[1, 1, 1, 1]`.
- Material `metallicFactor`: `0`.
- Material `roughnessFactor`: `0.9`.
- Geometry attributes: `POSITION`, `TEXCOORD_0`, `NORMAL`.
- Vertices: `18432`.
- Triangles: `36860`.
- BBox dimensions: `[2.0, 2.0, 0.68]`.
- Texture: embedded PNG `512x512`, RGBA.
- Alpha min/max: `0/255`.
- Unique alpha values: `256`.

Texture evidence:

```text
backend-optimized-glb-texture-0.png
```

## Simulator Result

The app loaded the GLB and drag rotation worked.

Evidence:

```text
backend-optimized-glb-app-preview.png
backend-optimized-glb-app-preview-after-drag.png
```

However, the rendered pet is still visually incomplete. It appears as separated texture fragments rather than a complete dog body.

## Diagnosis

The backend's new static geometry validation is not sufficient.

It confirms:

- A mesh exists.
- Normals exist.
- BBox is non-zero.
- The mesh is not trivially thin by bbox.
- The mesh is marked watertight.
- Texture alpha is valid.

But it does not confirm:

- The rendered model looks like the input pet.
- The subject texture is mapped coherently onto the body.
- Major visual regions are not separated into fragments.
- The dog silhouette is present from normal viewing angles.
- The generated mesh is a pet-shaped volume rather than a valid but wrong watertight surface.

Therefore this is still a backend generation-quality failure, not a frontend WebGL loading failure.

## Required Backend Next Fix

### Summary

The next backend target is not another static metadata check. The backend needs a production-quality generation pipeline:

```text
source image
-> subject segmentation / matting
-> subject bbox crop + safe padding + neutral background
-> source photo suitability gate
-> 3-5 candidate generations
-> GLB static validation
-> render-based visual validation
-> return best passing candidate or return error
```

### P0 - Add render-based visual validation

Static mesh checks are not enough. The backend should render the generated GLB from at least front, side, and three-quarter views, then compare visible output against expected subject mask.

Minimum recommended checks:

- Rendered visible non-transparent area ratio is above threshold.
- Rendered connected component count is low.
- Largest visible component covers most visible pixels.
- No large floating detached texture rectangles.
- The subject silhouette area is within a reasonable range.
- Side/front renders are not empty or stripe-like.

Suggested hard gates:

```text
largest_component_ratio >= 0.75
floating_component_count <= 2
visible_subject_area_ratio >= 0.12
stripe_or_sheet_score <= 0.25
render_views_passed >= 2
```

### P0 - Validate UV-to-texture coherence

The optimized GLB contains a full dog texture, but the app render shows disjoint fragments. The backend should validate that UV mapping preserves subject coherence.

Suggested checks:

- Render the textured mesh to an image.
- Compare rendered alpha/silhouette with source matting alpha.
- Detect whether the dog body has been split into disconnected islands.
- Fail the job if the rendered output does not resemble a complete pet.

### P0 - Return `error` instead of `done` when visual validation fails

If render-based validation fails, response should be:

```json
{
  "status": "error",
  "step": "Geometry visual validation failed",
  "output_url": null,
  "geometry_quality": "fail",
  "geometry_quality_score": 0.0,
  "error": "generated model is visually incomplete"
}
```

The app can then show a retry/photo guidance message instead of displaying a broken pet.

### P0 - Standardize the input before shape generation

The generator should not receive the original cluttered outdoor photo directly.

Required preprocessing:

- Run matting or segmentation first.
- Detect subject bbox from the mask.
- Crop to subject bbox.
- Add safe padding around the pet, recommended `20%..35%`.
- Place the pet on a neutral white or light-gray background.
- Feed the mask/cutout to shape generation if supported, not only to texture export.

This should happen before the 3D shape model runs.

### P0 - Generate multiple candidates and select the best

Single-image 3D generation is unstable. One attempt is not enough for a user-facing app.

Recommended MVP policy:

- Generate 3 candidates by default.
- Use different seeds.
- Try at least two crop paddings.
- Validate every candidate with static GLB checks and render-based visual checks.
- Return only the highest-scoring passing candidate.
- If all candidates fail, return `status: "error"` and do not expose a broken `.glb`.

### P1 - Improve generation input conditioning

Continue using the matting result, but use it earlier:

- Crop to subject bbox.
- Add safe padding.
- Remove leash/chain if possible.
- Use simple neutral background.
- Feed mask/cutout to shape generation, not only texture export.

### P1 - Add source photo suitability gate

This specific old photo is hard:

- Complex outdoor background.
- Dog is partly near frame edge.
- Leash/chain crosses the body.
- Side view and fur occlusion are complex.

If the generator cannot robustly handle this class of image, the backend should reject it before generation with a clear reason.

Recommended rejection message:

```text
这张照片不适合生成完整 3D。请使用宠物全身、无遮挡、背景简单的照片。
```

## Proposed Validation Metadata

The backend should expose metrics that match the actual visual gate:

```json
{
  "geometry_quality": "pass",
  "geometry_quality_score": 0.82,
  "geometry_validation": {
    "has_normals": true,
    "watertight": true,
    "render_views_passed": 3,
    "largest_component_ratio": 0.86,
    "floating_component_count": 0,
    "visible_subject_area_ratio": 0.31,
    "stripe_or_sheet_score": 0.08,
    "candidate_count": 3,
    "selected_candidate_index": 1
  }
}
```

If failed:

```json
{
  "status": "error",
  "step": "Geometry visual validation failed",
  "output_url": null,
  "geometry_quality": "fail",
  "geometry_quality_score": 0.0,
  "error": "generated model is visually incomplete"
}
```

## Verdict

Backend alpha and static GLB contract: passed.

Backend visual 3D generation: failed.

The next backend acceptance must be render-based, not only metadata/static geometry based.
