"""可见性检查不依赖模型，使用标准库unittest即可运行。"""

from types import SimpleNamespace
import unittest
from src.quality import assess_quality, point_is_usable


def point(**changes):
    values = dict(x=0.5, y=0.5, z=0.0, visibility=0.9, presence=0.9)
    values.update(changes)
    return SimpleNamespace(**values)


class QualityTests(unittest.TestCase):
    def test_no_person(self):
        usable, groups = assess_quality(())
        self.assertEqual(usable, ())
        self.assertTrue(all(count == 0 for count, total in groups.values()))

    def test_out_of_frame_and_invalid_coordinates(self):
        for changes in ({"x": -0.1}, {"y": 1.1}, {"z": float("nan")},
                        {"x": float("inf")}):
            with self.subTest(changes=changes):
                self.assertFalse(point_is_usable(point(**changes)))

    def test_both_confidences_required(self):
        self.assertFalse(point_is_usable(point(visibility=0.2)))
        self.assertFalse(point_is_usable(point(presence=0.2)))

    def test_upper_body_does_not_mean_full_body(self):
        points = [point() for _ in range(33)]
        points[27] = point(visibility=0.1)
        _, groups = assess_quality(points)
        self.assertEqual(groups["左臂"], (3, 3))
        self.assertEqual(groups["右臂"], (3, 3))
        self.assertEqual(groups["坐站/全身"], (7, 8))

    def test_missing_wrist_only_affects_its_arm(self):
        points = [point() for _ in range(33)]
        points[15] = point(x=1.2)
        _, groups = assess_quality(points)
        self.assertEqual(groups["左臂"], (2, 3))
        self.assertEqual(groups["右臂"], (3, 3))


if __name__ == "__main__":
    unittest.main()
