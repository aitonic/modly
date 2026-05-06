import io
import unittest

import numpy as np
from PIL import Image

from services.subject_matting import matte_subject


def rgba_png_bytes() -> bytes:
    image = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
    for x in range(1, 3):
        for y in range(1, 3):
            image.putpixel((x, y), (0, 0, 0, 255))
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class SubjectMattingTests(unittest.TestCase):
    def test_preserves_rgba_subject_alpha_for_black_fur(self) -> None:
        result = matte_subject(rgba_png_bytes())
        image = Image.open(io.BytesIO(result.bytes)).convert("RGBA")
        alpha = np.asarray(image)[:, :, 3]

        self.assertEqual(result.mode, "RGBA")
        self.assertEqual(result.alpha_source, "matting")
        self.assertTrue(np.any(alpha == 0))
        self.assertTrue(np.any(alpha == 255))
        self.assertEqual(image.getpixel((1, 1)), (0, 0, 0, 255))


if __name__ == "__main__":
    unittest.main()
