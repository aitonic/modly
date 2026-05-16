import argparse
import json
from pathlib import Path

from PIL import Image
import trimesh

from services.mps_texture_bake import apply_mps_uv_bake_multi_view


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--glb", required=True)
    parser.add_argument("--sources-json", required=True)
    parser.add_argument("--resolution", type=int, default=512)
    args = parser.parse_args()

    glb_path = Path(args.glb)
    sources_payload = json.loads(Path(args.sources_json).read_text())
    sources = [
        {
            "index": item.get("index"),
            "label": item["label"],
            "image": Image.open(item["image_path"]).convert("RGBA"),
        }
        for item in sources_payload
    ]

    loaded = trimesh.load(glb_path, force="scene")
    result = apply_mps_uv_bake_multi_view(loaded, sources, args.resolution)
    glb_path.write_bytes(trimesh.exchange.gltf.export_glb(result.mesh, include_normals=True))
    print(json.dumps({
        "texture_observed_coverage": result.observed_coverage,
        "texture_filled_coverage": result.filled_coverage,
        "texture_low_confidence_coverage": result.low_confidence_coverage,
    }))


if __name__ == "__main__":
    main()
