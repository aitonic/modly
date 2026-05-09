import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from services.multi_view_preparation import prepare_multi_view_source_set


def image_bytes(*, boundary: bool = False) -> bytes:
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    start = 0 if boundary else 16
    end = 48
    for y in range(start, end):
        for x in range(start, end):
            image.putpixel((x, y), ((x * 5) % 255, (y * 7) % 255, 120, 255))
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class MultiViewPreparationTests(unittest.TestCase):
    def test_prepares_each_source_view_with_traceable_status(self) -> None:
        views = prepare_multi_view_source_set(
            [image_bytes(), image_bytes()],
            ["front", "left"],
            filenames=["front.png", "left.png"],
        )

        self.assertEqual(len(views), 2)
        self.assertTrue(all(view.accepted for view in views))
        self.assertEqual(views[0].index, 0)
        self.assertEqual(views[0].label, "front")
        self.assertEqual(views[0].filename, "front.png")
        self.assertEqual(views[0].alpha_source, "matting")
        self.assertEqual(views[0].prepared_width, 512)
        self.assertEqual(views[0].prepared_height, 512)
        self.assertIn("visible_subject_coverage", views[0].suitability_metrics)

    def test_rejects_boundary_cropped_source_view_without_aborting_set(self) -> None:
        views = prepare_multi_view_source_set(
            [image_bytes(boundary=True), image_bytes()],
            ["front", "left"],
        )

        self.assertFalse(views[0].accepted)
        self.assertTrue(views[1].accepted)
        self.assertIn("cropped by image boundary", views[0].errors[0])

    def test_writes_debug_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            views = prepare_multi_view_source_set(
                [image_bytes()],
                ["front"],
                artifacts_dir=Path(tmp),
            )

            self.assertTrue(views[0].accepted)
            self.assertTrue((Path(tmp) / "source-view-0.normalized.png").exists())
            self.assertTrue((Path(tmp) / "source-view-0.matted.png").exists())
            self.assertTrue((Path(tmp) / "source-view-0.prepared.png").exists())


if __name__ == "__main__":
    unittest.main()
