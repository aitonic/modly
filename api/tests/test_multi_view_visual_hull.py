import unittest

from PIL import Image, ImageDraw

from services.multi_view_visual_hull import VisualHullSource, build_visual_hull_mesh


def rgba_mask(size: int, ellipse: tuple[int, int, int, int]) -> Image.Image:
    image = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse(ellipse, fill=(120, 90, 60, 255))
    return image


class MultiViewVisualHullTests(unittest.TestCase):
    def test_builds_volume_from_front_and_side_silhouettes(self) -> None:
        front = rgba_mask(96, (28, 14, 68, 82))
        side = rgba_mask(96, (12, 20, 84, 76))

        mesh = build_visual_hull_mesh([
            VisualHullSource("front", front),
            VisualHullSource("right", side),
        ], resolution=40)

        self.assertGreater(len(mesh.vertices), 0)
        self.assertGreater(len(mesh.faces), 0)
        self.assertGreater(float(mesh.extents[2]), float(mesh.extents[0]) * 1.25)
        self.assertGreater(float(mesh.extents[1]), float(mesh.extents[0]) * 1.2)


if __name__ == "__main__":
    unittest.main()
