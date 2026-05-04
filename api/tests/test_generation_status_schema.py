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


if __name__ == "__main__":
    unittest.main()
