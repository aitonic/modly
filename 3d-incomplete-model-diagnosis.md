# 3D Incomplete Model Diagnosis

Date: 2026-05-06

## Symptom

Using the previous dog photo, the updated backend now returns a real-alpha textured `.glb`, and the mobile app loads it successfully. The black matte problem is fixed, but the visible 3D pet still looks incomplete: the dog appears as a curled or broken surface rather than a complete body.

## Repro Loop

Input image:

```text
/Users/yyzhao/Documents/Code/pet-moment/Weixin Image_20260506140030_2512_15.jpg
```

Backend:

```text
http://127.0.0.1:8765
```

Job:

```text
f3f6c9cc-d3f6-408e-b6c2-d31918e8de59
```

Output:

```text
/workspace/Default/1778071882_37087d3a.glb
```

Evidence screenshots:

```text
backend-alpha-glb-app-preview.png
backend-alpha-glb-app-preview-after-drag.png
backend-alpha-glb-app-preview-preserve-alpha.png
```

## Findings

### 1. Alpha output is correct

The backend now returns:

```json
{
  "color_source": "texture",
  "device_used": "mps",
  "texture_has_alpha": true,
  "alpha_source": "matting",
  "material_alpha_mode": "BLEND"
}
```

Decoded embedded texture:

- PNG `512x512`.
- RGBA color type.
- Alpha min `0`.
- Alpha max `255`.
- Unique alpha values `256`.
- Transparent pixels `181930`.
- Partial-alpha pixels `9707`.
- Opaque pixels `70507`.

This proves the black matte issue is no longer the primary cause.

### 2. Frontend legacy black-matte mitigation was still harming true-alpha textures

The app still applied the old edge-connected black cutout to the new RGBA texture.

Measured impact on the true-alpha texture:

- Hidden opaque pixels: `1518` of `70507`, about `2.15%`.
- Hidden partial-alpha pixels: `4721` of `9707`, about `48.6%`.

This made fur edges look more broken than necessary.

Frontend fix applied:

- If a generated texture already has useful alpha, preserve the backend alpha.
- Do not replace it with the old black-threshold alpha map.
- Keep the old heuristic only for legacy RGB black-matte GLB files.

Result:

- The black matte remains gone.
- The dog texture is visibly less cut away.
- The model still has incomplete/curled geometry, so frontend alpha was not the only cause.

### 3. GLB geometry exists, but generated shape is poor

GLB structure:

- Header: `glTF`.
- Mesh count: `1`.
- Material count: `1`.
- Image count: `1`.
- Texture count: `1`.
- Vertex count: `505236`.
- Triangle count: `1010540`.
- Degenerate triangles: `461`.
- Position bbox: about `1.99 x 1.99 x 0.95`.
- UV range: `0..1`, no out-of-range UVs.
- Attributes: `POSITION`, `TEXCOORD_0`.
- Missing attributes: `NORMAL`, `TANGENT`.

The file is not empty and the UVs are not obviously invalid. The remaining incomplete shape is therefore a reconstruction-quality problem: the backend generated a dense mesh that does not represent a complete dog body.

## Root Cause

The immediate root cause is backend shape generation quality, not frontend loading.

The backend has fixed texture alpha, but the mesh generator still appears to reconstruct the dog as a partial curled surface. The likely contributing factors are:

- The source photo has a complex outdoor background.
- The dog is not a clean isolated product-style subject.
- The dog body touches or nearly touches image boundaries.
- A chain/leash crosses the body and can confuse subject shape.
- The image is a single side-view photo with partial occlusion and strong fur color variation.
- The generation pipeline likely uses the original image or weak subject conditioning for shape, while alpha/matting is mainly applied to texture output.
- The exported mesh has no normals, which can worsen lighting quality, though it does not explain the missing body by itself.

## Recommended Backend Fixes

### P0 - Use the alpha/mask for shape generation, not only texture export

The matting result should feed the 3D shape generation stage.

Required:

- Detect subject bbox from alpha.
- Crop to subject bbox.
- Add safe padding around the subject, recommended `15%..25%`.
- Render the subject on a neutral background before calling the shape model.
- Pass the mask or RGBA cutout to the generator if the model supports it.

Do not generate shape from the original cluttered photo while only applying alpha at the texture stage.

### P0 - Add geometry acceptance validation

Before returning `status: "done"`, render or analyze the generated mesh.

Minimum validation:

- Mesh has normals, or normals are computed before export.
- Mesh has a reasonable closed-body silhouette from front and side views.
- Rendered silhouette overlaps the source alpha mask above a threshold.
- The model is not a thin curled sheet.
- The subject is not missing major body regions such as head, torso, legs, or tail.

Suggested metric:

```text
rendered_silhouette_iou_with_source_mask >= 0.55
```

If validation fails, return `status: "error"` with a clear reason instead of returning a broken `.glb`.

### P1 - Add input quality gate

The backend should reject or warn on images that are likely to produce broken 3D:

- Multiple animals.
- Subject cropped by image boundary.
- Heavy leash/chain occlusion.
- Complex background too close to subject.
- Subject too small.
- Blurry subject.
- Body not sufficiently visible.

For the app, this can become a user-facing message:

```text
这张照片不适合生成完整 3D。请使用宠物全身、无遮挡、背景简单的照片。
```

### P1 - Export normals

The GLB should include `NORMAL`.

Recommended:

- Compute vertex normals after remesh/export.
- Keep `TEXCOORD_0`.
- Keep `baseColorFactor: [1, 1, 1, 1]`.
- Keep `alphaMode: "BLEND"` for fur.

Normals will not fix missing geometry, but they improve visual stability in Three.js/WebView.

### P2 - Add model-quality metadata

Recommended status fields:

```json
{
  "geometry_quality": "pass",
  "geometry_quality_score": 0.73,
  "geometry_validation": {
    "has_normals": true,
    "silhouette_iou": 0.68,
    "thin_sheet_risk": false,
    "major_parts_missing": false
  }
}
```

The app can ignore these fields initially, but backend tests can assert them.

## Frontend Position

The frontend can safely:

- Preserve real backend alpha.
- Keep legacy black-matte mitigation only for old RGB outputs.
- Auto-center and auto-scale the model.
- Provide drag rotation.

The frontend cannot reconstruct missing 3D geometry. If the backend mesh is a curled sheet or missing major body regions, Three.js can only display that broken mesh.

## Conclusion

The black-background bug is fixed. The remaining incomplete 3D shape is a backend generation-quality issue.

Next backend target:

1. Feed the matted subject/mask into shape generation.
2. Add geometry validation before returning `done`.
3. Reject unsuitable source photos or return a clear retry message.
4. Export normals for stable mobile rendering.

## Issue Breakdown

The AFK implementation slices and test plan are documented in:

```text
docs/3d-incomplete-model-quality-issues.md
```
