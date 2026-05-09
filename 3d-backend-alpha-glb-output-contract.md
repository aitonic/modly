# 3D Backend Alpha GLB Output Contract

Date: 2026-05-06

## Scope

This contract applies only to the 3D generation service used by the mobile app home Three.js scene.

It does not define the app's general backend, auth backend, AI chat backend, or user data backend.

## Current Problem

The current generated `.glb` can contain an embedded RGB texture with a black matte background and no alpha channel.

In that output:

- The background is encoded as real black RGB pixels.
- Black pet fur is also encoded as real black RGB pixels.
- The material can apply a dark `baseColorFactor`, making the whole model darker.
- The frontend cannot reliably know which black pixels are background and which are pet body.

The frontend currently uses an edge-connected black cutout heuristic in `PetScene.tsx`, but this is only a compatibility mitigation. It cannot be perfect when the subject itself contains true black fur.

## Required Backend Output

### 0. Implementation goal

Backend implementation is considered complete only when a generated pet `.glb` can be loaded by the current mobile app without the frontend black-matte heuristic being required for visual correctness.

The backend should treat real-alpha textured GLB as the product output, not as an optional enhancement.

For product acceptance, the output must also render as a complete pet. A technically valid `.glb` is not enough if the rendered model appears as broken texture fragments, curled sheets, detached rectangles, or missing major body regions.

### 1. Return only textured GLB

For successful public pet generation, the final status response must remain:

```json
{
  "status": "done",
  "output_url": "/workspace/Default/example.glb",
  "color_source": "texture",
  "device_used": "mps",
  "error": null
}
```

The app accepts only:

- `output_url` starts with `/workspace/`
- `output_url` ends with `.glb`
- `color_source` is `texture`
- `device_used` is `mps`

Recommended new success metadata:

```json
{
  "status": "done",
  "output_url": "/workspace/Default/example.glb",
  "color_source": "texture",
  "device_used": "mps",
  "geometry_mode": "reconstruction",
  "texture_has_alpha": true,
  "alpha_source": "matting",
  "material_alpha_mode": "BLEND",
  "error": null
}
```

Recommended new failure metadata:

```json
{
  "status": "error",
  "progress": 100,
  "step": "Alpha validation failed",
  "output_url": null,
  "color_source": "texture",
  "device_used": "mps",
  "texture_has_alpha": false,
  "alpha_source": "none",
  "material_alpha_mode": null,
  "error": "generated texture does not contain usable alpha"
}
```

The frontend can continue to ignore these extra fields for MVP, but backend smoke tests should assert them.

Recommended visual-quality success metadata:

```json
{
  "geometry_mode": "reconstruction",
  "geometry_quality": "pass",
  "geometry_quality_score": 0.82,
  "geometry_validation": {
    "has_normals": true,
    "watertight": true,
    "render_views_passed": 3,
    "largest_component_ratio": 0.86,
    "floating_component_count": 0,
    "visible_subject_area_ratio": 0.31,
    "stripe_or_sheet_score": 0.08
  }
}
```

Recommended visual-quality failure metadata:

```json
{
  "status": "error",
  "progress": 100,
  "step": "Geometry visual validation failed",
  "output_url": null,
  "geometry_quality": "fail",
  "geometry_quality_score": 0.0,
  "geometry_validation": {
    "render_views_passed": 0,
    "largest_component_ratio": 0.42,
    "floating_component_count": 7,
    "visible_subject_area_ratio": 0.06,
    "stripe_or_sheet_score": 0.71
  },
  "error": "generated model is visually incomplete"
}
```

### 2. Texture must preserve real alpha

“Real alpha” means the pet texture stores transparency as actual alpha data, not as black, white, green, or any other matte color.

Acceptable forms:

- Embedded PNG texture inside GLB with RGBA channels.
- External or embedded WebP texture with alpha, if Three.js/iOS WebView loads it reliably.
- GLB material using `baseColorTexture` whose image alpha channel marks background as transparent.

Required pixel rule:

- Pet subject pixels: alpha near opaque, normally `A = 255`.
- Background pixels: alpha transparent, normally `A = 0`.
- Soft hair edge pixels: alpha may be partial, such as `A = 32..224`, to avoid jagged outlines.

Minimum alpha quality rule:

- At least one texture used by the visible pet material must have an alpha-capable format.
- The alpha channel must contain more than one unique value, unless the backend intentionally uses hard `MASK` output.
- The transparent region must not be empty.
- The opaque region must not be empty.
- The texture must not use black RGB pixels as the only background-removal signal.

Not acceptable:

- RGB texture with black background.
- RGB texture with white background.
- Texture where transparency is represented only by a mask color.
- GLB that requires the frontend to guess background by color threshold.

### 3. GLB material must use transparency correctly

The generated GLB should express the texture as a standard PBR material that Three.js can load without custom shader logic.

Material requirements:

- Use `baseColorTexture` for the pet texture.
- Set base color factor to neutral white: `[1, 1, 1, 1]`.
- Do not multiply the texture by dark gray, such as `[0.4, 0.4, 0.4, 1]`.
- If alpha is present, set material alpha mode to one of:
  - `BLEND` for soft edges.
  - `MASK` with a reasonable cutoff for hard cutout output.
- Keep roughness high enough for stable mobile lighting, recommended `roughnessFactor >= 0.75`.
- Keep metalness low for pets, recommended `metallicFactor = 0`.

### 4. Geometry and texture alignment

The output should be directly loadable by:

```ts
loader.load(`${apiBaseUrl}${job.output_url}`, (gltf) => {
  scene.add(gltf.scene);
});
```

Required:

- The model is centered near origin or has a valid bounding box.
- The model has non-zero dimensions.
- UVs match the texture.
- Texture is embedded or served through the GLB path without extra auth.
- File can be loaded by `GLTFLoader` in iOS WebView.

Recommended:

- Longest dimension normalized to a stable preview range.
- Texture size `512x512` for MVP mobile performance.
- Total GLB size should remain small enough for mobile WebView preview.

### 5. Geometry mode must be explicit

Public generation may produce either of these geometry modes:

- `reconstruction`: a source-colored pet-body reconstruction attempt. This is the public success mode and must pass render-based visual completeness validation before the backend returns `status: "done"`.
- `complete_cutout` / `cutout_preview`: fallback preview modes only. They may be useful for debugging or temporary UI preview, but they are not accepted as the final 3D pet model.

The backend should serialize `geometry_mode` when it knows which mode produced the file. Existing clients may ignore this field.

Do not describe a `complete_cutout` as a reconstructed pet body. It is not a valid final product output for the current public goal.

## Backend Validation Checklist

Before returning `status: "done"`, the backend should validate the generated file.

Minimum checks:

- File exists under `WORKSPACE_DIR`.
- File extension is `.glb`.
- GLB header is `glTF`.
- At least one mesh exists.
- At least one material uses a texture.
- Texture image has alpha, or material alpha mode is set with a valid alpha-capable texture.
- Texture is not a flat or matte-only image.
- Material base color factor is not darkening the texture.
- If `texture_has_alpha: true`, decoded texture pixels prove that transparent and opaque regions both exist.
- If `material_alpha_mode` is `BLEND`, soft edges are allowed and preferred for fur.
- If `material_alpha_mode` is `MASK`, alpha cutoff must not delete major subject regions.

Visual validation checks:

- Render the generated GLB from front, side, and three-quarter views.
- The rendered output should be one mostly coherent pet-shaped subject, not detached fragments.
- The largest connected visible component should cover most visible pixels.
- Floating detached texture rectangles should be absent or minimal.
- Visible subject area should not be too small.
- The result should not be a thin stripe, folded sheet, or curled billboard.
- At least two of three rendered views should pass visual validation.

Suggested visual gates:

```text
largest_component_ratio >= 0.75
floating_component_count <= 2
visible_subject_area_ratio >= 0.12
stripe_or_sheet_score <= 0.25
render_views_passed >= 2
```

If any P0 visual gate fails, return `status: "error"` instead of `done`.

Static GLB checks and `geometry_quality: "pass"` are not sufficient for `reconstruction` acceptance. They only prove that a file is structurally plausible.

Sheet-like or cutout-only output fails the final 3D contract. If the backend exposes such an asset, mark it as fallback/preview rather than `geometry_quality: "pass"`.

Suggested output metadata extension:

```json
{
  "status": "done",
  "output_url": "/workspace/Default/example.glb",
  "color_source": "texture",
  "device_used": "mps",
  "geometry_mode": "reconstruction",
  "texture_has_alpha": true,
  "alpha_source": "segmentation",
  "material_alpha_mode": "BLEND",
  "error": null
}
```

The frontend does not require these new fields for MVP, but they make contract smoke tests much clearer.

## Backend Modules To Build Or Modify

The backend can implement this without changing the mobile app request flow.

Recommended modules:

1. Image preprocessing module
   - Input: uploaded `image/*`.
   - Output: normalized source image plus subject crop.
   - Responsibility: image validation, orientation correction, dimension normalization, subject bbox crop, safe padding, and neutral background generation.

2. Subject segmentation or matting module
   - Input: normalized source image.
   - Output: alpha mask or RGBA cutout.
   - Responsibility: separate pet subject from background, including soft fur edges when possible.

3. Source photo suitability module
   - Input: normalized source image, subject mask, and optional semantic hints.
   - Output: pass/fail plus retry guidance.
   - Responsibility: reject images that are too cropped, too cluttered, too blurry, too occluded, too small, or contain multiple animals.

4. Candidate generation module
   - Input: conditioned subject image and generation settings.
   - Output: multiple candidate meshes and textures.
   - Responsibility: run 3-5 attempts with different seeds, crop padding, and safe generation parameters.

5. Generation adapter module
   - Input: source image, optional alpha/mask, optional semantic hints from `params`.
   - Output: raw generated mesh and texture assets.
   - Responsibility: call the active Modly/Hunyuan3D generation path without leaking model-specific details into API handlers.

6. GLB export module
   - Input: generated mesh, UVs, RGBA texture.
   - Output: `.glb`.
   - Responsibility: write glTF-compatible material using `baseColorTexture`, neutral `baseColorFactor`, alpha mode, roughness, and metalness.

7. GLB validation module
   - Input: generated `.glb` path.
   - Output: validation result and metadata.
   - Responsibility: block bad outputs before status becomes `done`.

8. Render-based visual validation module
   - Input: candidate `.glb`, source subject mask, and render settings.
   - Output: visual score, pass/fail, and rejection reasons.
   - Responsibility: render front/side/three-quarter previews, compute connected components and visible-area metrics, and select the best complete candidate.

The deepest modules should be the GLB validation module and render-based visual validation module. They expose small interfaces and contain most acceptance logic, so they can be tested without running GPU generation.

Suggested interface shape:

```text
validate_generated_glb(path) -> {
  ok,
  color_source,
  texture_has_alpha,
  alpha_source,
  material_alpha_mode,
  errors[]
}
```

```text
validate_rendered_candidate(path, source_mask) -> {
  ok,
  score,
  render_views_passed,
  largest_component_ratio,
  floating_component_count,
  visible_subject_area_ratio,
  stripe_or_sheet_score,
  errors[]
}
```

## API Compatibility Rules

Do not require the mobile app to manage the backend process.

Do not require the mobile app to send LLM metadata for MVP.

Do not change the required upload field:

```text
image=@/path/to/pet.jpg
```

Optional `params` may be used for future conditioning. If added, it must remain optional and backward-compatible:

```json
{
  "subject_prompt": "single small dog, white fur with black and tan patches, side view",
  "preserve_black_fur": true,
  "require_alpha_texture": true
}
```

If `require_alpha_texture` is present and true, the backend must fail the job when alpha validation fails.

For this product, the backend should behave as if `require_alpha_texture` is true by default.

## What LLMs Can Do

LLMs can help extract semantic hints from the input image before generation, but they should not be the only source of alpha.

Useful LLM or vision-model outputs:

- Pet species: dog, cat, rabbit, other.
- Main colors: white fur, black fur, brown patch, gray tail.
- Pose: sitting, standing, side view, front view.
- Subject description for generation prompt.
- Warnings: low light, multiple pets, cropped subject, cluttered background.

Example metadata:

```json
{
  "species": "dog",
  "fur_colors": ["white", "black", "tan"],
  "pose": "side view",
  "background_complexity": "simple",
  "quality_warnings": ["black fur touches black background"]
}
```

This metadata can be sent to the 3D backend as optional `params`, if the backend supports prompt or conditioning:

```json
{
  "subject_prompt": "single small dog, white fur with black and tan patches, side view",
  "preserve_black_fur": true,
  "require_alpha_texture": true
}
```

But LLM output must not replace image segmentation. True alpha should come from one of:

- A segmentation model producing a subject mask.
- A matting model producing soft hair-edge alpha.
- A generation pipeline that natively outputs transparent texture maps.

LLMs should not be used as the final judge of 3D completeness. They may help classify the input photo and generate text prompts, but the backend must still run render-based validation on the actual `.glb`.

## Recommended Backend Pipeline

1. Receive uploaded image.
2. Validate image type and dimensions.
3. Run subject detection or segmentation to isolate the pet.
4. Reject unsuitable source photos before GPU generation when the subject is cropped, heavily occluded, too small, blurry, or surrounded by complex background.
5. Crop to the subject bbox and add safe padding, recommended `20%..35%`.
6. Render the subject onto a neutral white or light-gray background for shape generation.
7. Produce an RGBA cutout texture where background alpha is `0`.
8. Run 3-5 image-to-3D candidate generations using different seeds, crop padding, and safe generation parameters.
9. Feed the mask/cutout into shape generation if the model supports it, not only into texture export.
10. Bake or attach the RGBA texture to each candidate mesh.
11. Export candidate `.glb` files with standard glTF material alpha settings.
12. Validate GLB texture alpha, material factors, normals, and static geometry.
13. Render each candidate from front, side, and three-quarter views.
14. Score render completeness and reject broken texture fragments, curled sheets, detached rectangles, and missing major body regions.
15. Return the highest-scoring candidate only if it passes visual validation.

If alpha, static geometry, or visual validation fails, the backend should return `status: "error"` rather than a visually broken `.glb`.

## Source Photo Suitability Gate

The backend should avoid spending GPU time on photos that are unlikely to generate complete 3D.

Reject or warn when:

- Pet body is cropped by image boundary.
- Pet is not mostly full-body.
- Subject is too small in the frame.
- Background is highly cluttered and close to the subject.
- Leash, chain, cage, hand, furniture, or other object heavily occludes the pet.
- Multiple animals are present.
- Image is too blurry or low-light.
- Pose is too extreme for single-image reconstruction.

Recommended user-facing retry message:

```text
这张照片不适合生成完整 3D。请使用宠物全身、无遮挡、背景简单的照片。
```

## Multi-Candidate Selection

Single-image 3D generation is unstable. The backend should not rely on one generation attempt for production output.

Recommended MVP policy:

- Generate 3 candidates by default.
- Use different random seeds.
- Try at least two crop paddings, such as `20%` and `35%`.
- Keep texture resolution at the mobile-safe value unless memory allows more.
- Run the same GLB and render validation on every candidate.
- Return the highest-scoring passing candidate.
- If all candidates fail, return `status: "error"` with a retry reason.

This improves the probability that the app displays a complete pet without requiring user intervention.

## Backend Test Plan

Tests should verify external behavior and file contract, not GPU internals.

Unit tests:

- GLB validator accepts a fixture GLB with RGBA texture and `BLEND` alpha mode.
- GLB validator rejects a fixture GLB with RGB black matte texture.
- GLB validator rejects dark `baseColorFactor` that visibly dims the texture.
- GLB validator rejects missing mesh.
- GLB validator rejects missing texture.
- GLB validator reports `texture_has_alpha`, `material_alpha_mode`, and validation errors.

Integration tests:

- `POST /generate/from-image` followed by polling returns `done` only for valid alpha-textured `.glb`.
- Invalid alpha output returns `status: "error"` with a clear `error` string and no `output_url`.
- Valid output remains loadable from `/workspace/...`.
- Valid output keeps `color_source: "texture"` and `device_used: "mps"`.
- Broken visual candidate returns `status: "error"` and no `output_url`.
- Multi-candidate generation returns the highest-scoring passing GLB, not the first generated file.
- Unsuitable source photo returns a clear retry error before GPU generation when possible.

Manual acceptance:

- Generate a white pet on dark background.
- Generate a black pet on dark background.
- Generate a pet with mixed black/white fur.
- Load each result in the mobile app home Three.js scene.
- Confirm no black rectangular or matte-like background remains.
- Confirm black fur remains visible and is not cut out as background.
- Confirm the pet body is visually complete from initial view and after drag rotation.
- Confirm no large detached texture rectangles or floating fragments appear.

## Frontend Position

The app will keep its current viewer-side compatibility mitigation for old GLB files:

- Edge-connected black alpha cutout.
- Near-black subject pixel lifting.
- Auto-center and auto-scale.
- Drag rotation.

However, the desired production contract is backend-generated real alpha. Once the backend emits valid alpha GLB consistently, the frontend heuristic can be removed or limited to legacy assets.
