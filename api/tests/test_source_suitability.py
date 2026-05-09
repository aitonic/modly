import io
import unittest

from PIL import Image

from services.source_suitability import validate_source_photo


def image_bytes(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class SourceSuitabilityTests(unittest.TestCase):
    def test_accepts_subject_with_margin_and_detail(self) -> None:
        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        for y in range(12, 52):
            for x in range(12, 52):
                value = 80 if (x + y) % 2 == 0 else 220
                image.putpixel((x, y), (value, 0, 0, 255))

        result = validate_source_photo(image_bytes(image))

        self.assertTrue(result.ok, result.errors)
        self.assertEqual(result.metrics["alpha_bbox_boundary_contact"], False)
        self.assertGreater(result.metrics["visible_subject_coverage"], 0.08)
        self.assertEqual(result.metrics["cropped_body_risk"], False)

    def test_rejects_boundary_cropped_subject(self) -> None:
        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        for y in range(0, 40):
            for x in range(8, 48):
                image.putpixel((x, y), (120, 0, 0, 255))

        result = validate_source_photo(image_bytes(image))

        self.assertFalse(result.ok)
        self.assertIn("cropped by image boundary", result.errors[0])
        self.assertEqual(result.metrics["alpha_bbox_boundary_contact"], True)
        self.assertEqual(result.metrics["cropped_body_risk"], True)

    def test_rejects_tiny_subject(self) -> None:
        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        for y in range(20, 28):
            for x in range(20, 28):
                image.putpixel((x, y), (120, 0, 0, 255))

        result = validate_source_photo(image_bytes(image))

        self.assertFalse(result.ok)
        self.assertIn("too small", result.errors[0])
        self.assertLess(result.metrics["visible_subject_coverage"], 0.08)
        self.assertEqual(result.metrics["cropped_body_risk"], True)

    def test_rejects_partial_body_subject_by_boundary_contact(self) -> None:
        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        for y in range(8, 56):
            for x in range(0, 44):
                value = 80 if (x + y) % 2 == 0 else 220
                image.putpixel((x, y), (value, 0, 0, 255))

        result = validate_source_photo(image_bytes(image))

        self.assertFalse(result.ok)
        self.assertIn("cropped by image boundary", result.errors[0])
        self.assertEqual(result.metrics["alpha_bbox_boundary_contact"], True)


if __name__ == "__main__":
    unittest.main()
