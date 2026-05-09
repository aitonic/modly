import unittest

from schemas.generation import JobStatus


class GenerationStatusSchemaTests(unittest.TestCase):
    def test_job_status_serializes_color_source_and_device_used(self) -> None:
        status = JobStatus(
            job_id="job-1",
            status="done",
            progress=100,
            color_source="vertex_color",
            device_used="mps",
        )

        data = status.model_dump()
        self.assertEqual(data["color_source"], "vertex_color")
        self.assertEqual(data["device_used"], "mps")

    def test_job_status_serializes_alpha_contract_metadata(self) -> None:
        status = JobStatus(
            job_id="job-alpha",
            status="done",
            progress=100,
            color_source="texture",
            device_used="mps",
            texture_has_alpha=True,
            alpha_source="matting",
            material_alpha_mode="BLEND",
        )

        data = status.model_dump()
        self.assertEqual(data["texture_has_alpha"], True)
        self.assertEqual(data["alpha_source"], "matting")
        self.assertEqual(data["material_alpha_mode"], "BLEND")

    def test_job_status_serializes_geometry_quality_metadata(self) -> None:
        status = JobStatus(
            job_id="job-geometry",
            status="done",
            progress=100,
            geometry_mode="complete_cutout",
            geometry_quality="pass",
            geometry_quality_score=0.9,
            texture_method="image_projection",
            geometry_validation={
                "has_normals": True,
                "thin_sheet_risk": False,
            },
        )

        data = status.model_dump()
        self.assertEqual(data["geometry_mode"], "complete_cutout")
        self.assertEqual(data["geometry_quality"], "pass")
        self.assertEqual(data["geometry_quality_score"], 0.9)
        self.assertEqual(data["texture_method"], "image_projection")
        self.assertEqual(data["geometry_validation"]["has_normals"], True)

    def test_job_status_serializes_multi_view_metadata(self) -> None:
        status = JobStatus(
            job_id="job-multi",
            status="error",
            progress=100,
            input_mode="multi_view",
            source_view_count=2,
            accepted_source_view_count=1,
            source_views=[
                {"index": 0, "label": "front", "accepted": True},
                {"index": 1, "label": "left", "accepted": False, "errors": ["duplicate view"]},
            ],
            view_coverage_quality="fail",
            view_coverage_errors=["duplicate view"],
            reconstruction_method="multi_view_reconstruction",
            multi_view_strategy="candidate_selection",
        )

        data = status.model_dump()
        self.assertEqual(data["input_mode"], "multi_view")
        self.assertEqual(data["source_view_count"], 2)
        self.assertEqual(data["accepted_source_view_count"], 1)
        self.assertEqual(data["source_views"][1]["errors"], ["duplicate view"])
        self.assertEqual(data["view_coverage_quality"], "fail")
        self.assertEqual(data["view_coverage_errors"], ["duplicate view"])
        self.assertEqual(data["reconstruction_method"], "multi_view_reconstruction")
        self.assertEqual(data["multi_view_strategy"], "candidate_selection")


if __name__ == "__main__":
    unittest.main()
