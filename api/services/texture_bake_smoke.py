import argparse
import json
from pathlib import Path

from PIL import Image
import trimesh

from services.glb_validation import validate_generated_glb
from services.mps_texture_bake import apply_mps_uv_bake


def run_texture_bake_smoke(output_path: Path, resolution: int = 128) -> dict:
    mesh = trimesh.creation.icosphere(subdivisions=2, radius=1.0)
    source = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
    for y in range(96):
        for x in range(96):
            dx = (x - 48) / 38
            dy = (y - 48) / 34
            if dx * dx + dy * dy <= 1.0:
                source.putpixel((x, y), (120 + x, 45 + y * 2, 35 + ((x + y) % 32), 255))

    result = apply_mps_uv_bake(mesh, source, resolution)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(trimesh.exchange.gltf.export_glb(result.mesh, include_normals=True))
    validation = validate_generated_glb(output_path, require_alpha_texture=False)
    return {
        "ok": validation.ok,
        "output_path": str(output_path),
        "color_source": validation.color_source,
        "texture_method": "mps_uv_bake",
        "texture_observed_coverage": result.observed_coverage,
        "texture_filled_coverage": result.filled_coverage,
        "texture_low_confidence_coverage": result.low_confidence_coverage,
        "errors": validation.errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--resolution", type=int, default=128)
    args = parser.parse_args()
    result = run_texture_bake_smoke(Path(args.output), args.resolution)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ok"] and result["color_source"] == "texture" else 1


if __name__ == "__main__":
    raise SystemExit(main())
