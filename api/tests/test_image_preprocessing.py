import io
import unittest

from PIL import Image

from services.image_preprocessing import MAX_IMAGE_DIMENSION, normalize_uploaded_image


class ImagePreprocessingTests(unittest.TestCase):
    def test_normalizes_valid_image_to_rgba_png(self) -> None:
        source = Image.new("RGB", (8, 4), (10, 20, 30))
        buf = io.BytesIO()
        source.save(buf, format="JPEG")

        normalized = normalize_uploaded_image(buf.getvalue())

        self.assertEqual(normalized.mode, "RGBA")
        self.assertEqual(normalized.width, 8)
        self.assertEqual(normalized.height, 4)
        self.assertTrue(normalized.bytes.startswith(b"\x89PNG"))

    def test_rejects_invalid_image_bytes(self) -> None:
        with self.assertRaises(ValueError):
            normalize_uploaded_image(b"not an image")

    def test_caps_large_image_dimensions(self) -> None:
        source = Image.new("RGB", (MAX_IMAGE_DIMENSION * 2, MAX_IMAGE_DIMENSION), (10, 20, 30))
        buf = io.BytesIO()
        source.save(buf, format="PNG")

        normalized = normalize_uploaded_image(buf.getvalue())

        self.assertLessEqual(max(normalized.width, normalized.height), MAX_IMAGE_DIMENSION)


if __name__ == "__main__":
    unittest.main()
