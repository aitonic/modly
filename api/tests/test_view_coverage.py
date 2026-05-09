import io
import unittest

from PIL import Image

from services.multi_view_preparation import prepare_multi_view_source_set
from services.view_coverage import validate_view_coverage


def image_bytes(offset: int = 0) -> bytes:
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for y in range(16, 48):
        for x in range(16 + offset, 48 + offset):
            if 0 <= x < 64:
                image.putpixel((x, y), ((x * 5) % 255, (y * 7) % 255, 120, 255))
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class ViewCoverageTests(unittest.TestCase):
    def test_passes_two_distinct_accepted_views(self) -> None:
        views = prepare_multi_view_source_set(
            [image_bytes(0), image_bytes(6)],
            ["front", "left"],
        )

        result = validate_view_coverage(views)

        self.assertTrue(result.ok)
        self.assertEqual(result.quality, "pass")

    def test_fails_duplicate_views(self) -> None:
        views = prepare_multi_view_source_set(
            [image_bytes(0), image_bytes(0)],
            ["front", "left"],
        )

        result = validate_view_coverage(views)

        self.assertFalse(result.ok)
        self.assertEqual(result.quality, "fail")
        self.assertIn("duplicate", result.errors[0])
        self.assertEqual(result.metrics["duplicate_pairs"], [[0, 1]])

    def test_fails_repeated_labels_without_distinct_view_hint(self) -> None:
        views = prepare_multi_view_source_set(
            [image_bytes(0), image_bytes(6)],
            ["front", "front"],
        )

        result = validate_view_coverage(views)

        self.assertFalse(result.ok)
        self.assertIn("labels", result.errors[0])

    def test_fails_when_too_few_views_are_accepted(self) -> None:
        views = prepare_multi_view_source_set([image_bytes(0)], ["front"])

        result = validate_view_coverage(views)

        self.assertFalse(result.ok)
        self.assertIn("at least two", result.errors[0])


if __name__ == "__main__":
    unittest.main()
