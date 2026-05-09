import tempfile
import unittest
from pathlib import Path

import trimesh

from services.multi_view_preparation import prepare_multi_view_source_set
from services.multi_view_texture_fusion import (
    annotate_glb_with_texture_evidence,
    build_texture_evidence_metrics,
)
from tests.test_view_coverage import image_bytes


class MultiViewTextureFusionTests(unittest.TestCase):
    def test_candidate_selection_metrics_mark_selected_view_contribution(self) -> None:
        views = prepare_multi_view_source_set(
            [image_bytes(0), image_bytes(6)],
            ["front", "left"],
        )

        metrics = build_texture_evidence_metrics(views, selected_source_view_index=1)

        self.assertEqual(metrics["texture_fusion_strategy"], "candidate_selection")
        self.assertEqual(metrics["texture_fused_coverage"], 0.0)
        self.assertEqual(metrics["per_view_texture_contribution"][0]["contribution"], 0.0)
        self.assertEqual(metrics["per_view_texture_contribution"][1]["contribution"], 1.0)
        self.assertIn("texture_conflict_score", metrics)

    def test_annotates_glb_geometry_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "asset.glb"
            trimesh.creation.icosphere(subdivisions=1).export(path)
            annotate_glb_with_texture_evidence(path, {
                "texture_fusion_strategy": "candidate_selection",
                "texture_observed_coverage": 1.0,
            })

            loaded = trimesh.load(path, force="scene")
            mesh = next(iter(loaded.geometry.values()))
            self.assertEqual(mesh.metadata["texture_fusion_strategy"], "candidate_selection")
            self.assertEqual(mesh.metadata["texture_observed_coverage"], 1.0)


if __name__ == "__main__":
    unittest.main()
