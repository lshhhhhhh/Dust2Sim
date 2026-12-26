"""Regressions for Dust II sightlines at shared triangle edges."""
import unittest

import cover
from cs2_map import XYZ, static_visible


class SightSegmentTests(unittest.TestCase):
    def test_reversing_a_grazing_ray_does_not_bypass_a_wall(self):
        # The LAN server blocks this segment in both directions. A single
        # float32 mesh query could let 6898 shoot back through the seam.
        for i, j, expected in [(6681, 6898, False), (6681, 6682, True)]:
            for a, b in [(i, j), (j, i)]:
                with self.subTest(source=a, target=b):
                    self.assertEqual(cover.clear(cover.eye(XYZ[a]), cover.eye(XYZ[b])), expected)
                    self.assertEqual(static_visible(a, b), expected)
