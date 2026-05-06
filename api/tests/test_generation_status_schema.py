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
            geometry_quality="pass",
            geometry_quality_score=0.9,
            geometry_validation={
                "has_normals": True,
                "thin_sheet_risk": False,
            },
        )

        data = status.model_dump()
        self.assertEqual(data["geometry_quality"], "pass")
        self.assertEqual(data["geometry_quality_score"], 0.9)
        self.assertEqual(data["geometry_validation"]["has_normals"], True)


if __name__ == "__main__":
    unittest.main()
