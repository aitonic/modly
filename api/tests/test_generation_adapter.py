import io
import unittest

from PIL import Image

from services.generation_adapter import build_generation_input


def rgba_png_bytes() -> bytes:
    image = Image.new("RGBA", (2, 2), (255, 0, 0, 255))
    image.putpixel((0, 0), (0, 0, 0, 0))
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class GenerationAdapterTests(unittest.TestCase):
    def test_adds_alpha_and_semantic_params_without_model_details(self) -> None:
        generation_input = build_generation_input(
            rgba_png_bytes(),
            {"require_alpha_texture": True, "subject_prompt": "black cat", "validate_source_suitability": False},
        )

        self.assertEqual(generation_input.matted_subject.mode, "RGBA")
        self.assertEqual(generation_input.params["require_alpha_texture"], True)
        self.assertEqual(generation_input.params["subject_prompt"], "black cat")
        self.assertEqual(generation_input.params["preserve_black_fur"], True)
        self.assertEqual(generation_input.params["alpha_source"], "matting")

    def test_prepares_shape_input_from_alpha_bbox_with_padding(self) -> None:
        image = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
        for x in range(8, 12):
            for y in range(7, 13):
                image.putpixel((x, y), (20, 30, 40, 255))
        output = io.BytesIO()
        image.save(output, format="PNG")

        generation_input = build_generation_input(output.getvalue(), {"validate_source_suitability": False})
        shape = Image.open(io.BytesIO(generation_input.shape_subject.bytes)).convert("RGBA")

        self.assertEqual(shape.size, (512, 512))
        self.assertEqual(shape.getpixel((0, 0))[3], 0)
        alpha = shape.getchannel("A")
        self.assertIsNotNone(alpha.getbbox())
        self.assertGreater(alpha.getextrema()[1], 240)


if __name__ == "__main__":
    unittest.main()
