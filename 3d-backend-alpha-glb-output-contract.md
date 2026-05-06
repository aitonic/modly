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

Suggested output metadata extension:

```json
{
  "status": "done",
  "output_url": "/workspace/Default/example.glb",
  "color_source": "texture",
  "device_used": "mps",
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
   - Output: normalized source image plus optional subject mask.
   - Responsibility: image validation, orientation correction, dimension normalization.

2. Subject segmentation or matting module
   - Input: normalized source image.
   - Output: alpha mask or RGBA cutout.
   - Responsibility: separate pet subject from background, including soft fur edges when possible.

3. Generation adapter module
   - Input: source image, optional alpha/mask, optional semantic hints from `params`.
   - Output: raw generated mesh and texture assets.
   - Responsibility: call the active Modly/Hunyuan3D generation path without leaking model-specific details into API handlers.

4. GLB export module
   - Input: generated mesh, UVs, RGBA texture.
   - Output: `.glb`.
   - Responsibility: write glTF-compatible material using `baseColorTexture`, neutral `baseColorFactor`, alpha mode, roughness, and metalness.

5. GLB validation module
   - Input: generated `.glb` path.
   - Output: validation result and metadata.
   - Responsibility: block bad outputs before status becomes `done`.

The deepest module should be the GLB validation module: it exposes a small interface and contains most of the acceptance logic, so it can be tested without running GPU generation.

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

## Recommended Backend Pipeline

1. Receive uploaded image.
2. Validate image type and dimensions.
3. Run subject detection or segmentation to isolate the pet.
4. Produce an RGBA cutout texture where background alpha is `0`.
5. Run image-to-3D generation using the original image plus optional subject mask.
6. Bake or attach the RGBA texture to the mesh.
7. Export `.glb` with standard glTF material alpha settings.
8. Validate GLB texture alpha and material factors.
9. Return only `.glb` output if validation passes.

If alpha validation fails, the backend should return `status: "error"` rather than a visually black-matted textured GLB.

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

Manual acceptance:

- Generate a white pet on dark background.
- Generate a black pet on dark background.
- Generate a pet with mixed black/white fur.
- Load each result in the mobile app home Three.js scene.
- Confirm no black rectangular or matte-like background remains.
- Confirm black fur remains visible and is not cut out as background.

## Frontend Position

The app will keep its current viewer-side compatibility mitigation for old GLB files:

- Edge-connected black alpha cutout.
- Near-black subject pixel lifting.
- Auto-center and auto-scale.
- Drag rotation.

However, the desired production contract is backend-generated real alpha. Once the backend emits valid alpha GLB consistently, the frontend heuristic can be removed or limited to legacy assets.
