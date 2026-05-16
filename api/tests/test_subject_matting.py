import io
import unittest

import numpy as np
from PIL import Image

from services.subject_matting import matte_subject


def png_bytes(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class SubjectMattingTests(unittest.TestCase):
    def test_adds_alpha_for_solid_background_reference_view(self) -> None:
        image = Image.new("RGBA", (96, 96), (255, 255, 255, 255))
        for y in range(24, 72):
            for x in range(20, 76):
                image.putpixel((x, y), (120 + (x % 20), 80 + (y % 20), 60, 255))

        matted = matte_subject(png_bytes(image))
        alpha = np.asarray(Image.open(io.BytesIO(matted.bytes)).convert("RGBA").getchannel("A"))

        self.assertLess(float((alpha > 8).mean()), 0.60)
        self.assertGreater(float((alpha > 8).mean()), 0.20)
        self.assertEqual(int(alpha[0, 0]), 0)
        self.assertEqual(int(alpha[48, 48]), 255)


if __name__ == "__main__":
    unittest.main()
