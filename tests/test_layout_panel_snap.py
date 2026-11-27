"""Unit tests for precise panel snapping geometry (grid, panels, page, tolerances and ties)."""
import time
import unittest

from matplotlib.figure import Figure

from analisi.figure_export import MM
from analisi.layout_panels import LayoutPanel, SNAP_GRID_STEP, snap_box, snap_translation

CASES = {
    "page": (200, 150),
    "threshold_px": 6,
    "scales": (4, 8),
    "step": 5,
    "cases": [
        {
            "name": "align to another panel, X only",
            "initial": (20, 20, 50, 40),
            "references": ((72, 10, 104, 35),),
            "motion": (21, 17),
            "grid": False,
            "objects": True,
            "expected": ((22, 17), (21, 17)),
        },
        {
            "name": "grid, both axes",
            "initial": (20, 20, 50, 40),
            "references": (),
            "motion": (9, 6),
            "grid": True,
            "objects": False,
            "expected": ((10, 5), (9, 6)),
        },
        {
            "name": "tie between grid and reference",
            "initial": (20, 20, 50, 40),
            "references": ((52, 60, 84, 83),),
            "motion": (1, 0),
            "grid": True,
            "objects": True,
            "expected": ((2, 0), (1, 0)),
        },
        {
            "name": "target outside page",
            "initial": (20, 20, 51, 40),
            "references": ((170, 82, 195, 106),),
            "motion": (149, 7),
            "grid": False,
            "objects": True,
            "expected": ((149, 7), (149, 7)),
        },
    ],
}


def _mm_panel(rect):
    left, top, right, bottom = rect
    size = ((right - left) / MM, (bottom - top) / MM)
    return LayoutPanel(Figure(figsize=size), size, (left / MM, top / MM, 1.0))


class LayoutPanelSnapTests(unittest.TestCase):
    def test_reference_cases_match_in_mm_and_layout_inches(self):
        page_mm = CASES["page"]
        page_in = (page_mm[0] / MM, page_mm[1] / MM)
        for case in CASES["cases"]:
            for scale, expected in zip(CASES["scales"], case["expected"], strict=True):
                thresh_mm = CASES["threshold_px"] / scale
                with self.subTest(case=case["name"], scale=scale):
                    shift_mm, _ = snap_box(
                        case["initial"],
                        case["references"],
                        case["motion"],
                        page_mm,
                        tolerance=(thresh_mm, thresh_mm),
                        snap_grid=case["grid"],
                        snap_objects=case["objects"],
                        grid_step=CASES["step"],
                    )
                    self.assertEqual(shift_mm, expected)

                    panels = [_mm_panel(case["initial"]), *(_mm_panel(ref) for ref in case["references"])]
                    shift_in, _ = snap_translation(
                        panels,
                        {0},
                        (case["motion"][0] / MM, case["motion"][1] / MM),
                        page_in,
                        tolerance=(thresh_mm / MM, thresh_mm / MM),
                        snap_grid=case["grid"],
                        snap_objects=case["objects"],
                    )
                    self.assertAlmostEqual(shift_in[0] * MM, expected[0], places=9)
                    self.assertAlmostEqual(shift_in[1] * MM, expected[1], places=9)

    def test_threshold_boundary_at_six_logical_pixels(self):
        # At 4 logical px/mm, 6 logical px == 1.5 mm.
        page = (200 / MM, 150 / MM)
        thresh = (6 / 4) / MM
        panel = _mm_panel((20, 20, 50, 40))
        ref = _mm_panel((72, 10, 104, 35))
        # right=50 -> target left=72 requires motion=22; test around motion = 22 - 1.5 = 20.5 mm.
        exact_in, guides_exact = snap_translation(
            [panel, ref], {0}, (20.5 / MM, 17 / MM), page, tolerance=(thresh, thresh), snap_objects=True
        )
        self.assertAlmostEqual(exact_in[0] * MM, 22.0, places=9)
        self.assertAlmostEqual(guides_exact[0] * MM, 72.0, places=9)
        self.assertIsNone(guides_exact[1])

        outside_in, guides_out = snap_translation(
            [panel, ref], {0}, ((20.5 - 1e-3) / MM, 17 / MM), page, tolerance=(thresh, thresh), snap_objects=True
        )
        self.assertAlmostEqual(outside_in[0] * MM, 20.5 - 1e-3, places=9)
        self.assertEqual(guides_out, (None, None))

        # IEEE-754 boundary (0.3 vs 1.8 mm == exact 1.5 mm difference in inches).
        shift_fp, guides_fp = snap_box(
            (1.8 / MM, 10 / MM, 11.8 / MM, 20 / MM),
            ((0.3 / MM, 50 / MM, 0.3 / MM, 60 / MM),),
            (0.0, 0.0),
            page,
            tolerance=(thresh, thresh),
            snap_objects=True,
        )
        self.assertAlmostEqual(shift_fp[0] * MM, -1.5, places=9)
        self.assertAlmostEqual(guides_fp[0] * MM, 0.3, places=9)

    def test_independent_axes_center_alignment_and_page_references(self):
        page = (200, 150)
        # Selection width=20, height=20 -> initial center=(20, 20); motion=(79, 54) moves center to (99, 74).
        # Page center is (100, 75), within tol=1.5 on both axes.
        shift, guides = snap_box(
            (10, 10, 30, 30), (), (79, 54), page, tolerance=(1.5, 1.5), snap_objects=True
        )
        self.assertEqual(shift, (80.0, 55.0))
        self.assertEqual(guides, (100.0, 75.0))

        # Only Y snaps when X is out of threshold.
        shift_y, guides_y = snap_box(
            (10, 10, 30, 30), (), (60, 54), page, tolerance=(1.5, 1.5), snap_objects=True
        )
        self.assertEqual(shift_y, (60, 55.0))
        self.assertEqual(guides_y, (None, 75.0))

    def test_tie_breaking_rules_priority_target_and_motion(self):
        page = (200, 150)
        # 1. Shorter adjustment wins even if target is grid and farther is object.
        shift, guides = snap_box(
            (20, 20, 50, 40), ((51.4, 60, 80, 80),), (0.2, 0), page,
            tolerance=(1.5, 1.5), snap_grid=True, snap_objects=True, grid_step=5,
        )
        self.assertAlmostEqual(shift[0], 0.0, places=9)  # grid 20/50 is 0.2 away vs ref 51.4 is 1.2 away
        self.assertEqual(guides[0], 20)

        # 2. Equal distance: object/page (priority 0) beats grid (priority 1), even in inches with float noise.
        panels = [_mm_panel((20, 20, 50, 40)), _mm_panel((52, 60, 84, 83))]
        shift_in, guides_in = snap_translation(
            panels, {0}, (1 / MM, 0), (200 / MM, 150 / MM),
            tolerance=(1.5 / MM, 1.5 / MM), snap_grid=True, snap_objects=True,
        )
        self.assertAlmostEqual(shift_in[0] * MM, 2.0, places=9)
        self.assertAlmostEqual(guides_in[0] * MM, 52.0, places=9)

        # 3. Equal distance and priority: smaller destination coordinate wins (30 < 45 < 60).
        shift_t, guides_t = snap_box(
            (20, 20, 50, 40), (), (9, 0), page, tolerance=(1.5, 1.5), snap_grid=True, grid_step=5
        )
        self.assertEqual(shift_t[0], 10)
        self.assertEqual(guides_t[0], 30)

        # 4. Equal distance, priority, and target: smaller proposed shift wins.
        # Box width=2 (20..22 -> center=21). With motion=0 and target=20.5:
        # left=20 -> adj=+0.5 (proposed=+0.5); center=21 -> adj=-0.5 (proposed=-0.5).
        shift_m, guides_m = snap_box(
            (20, 20, 22, 40), ((20.5, 60, 40, 80),), (0, 0), page,
            tolerance=(1.0, 1.0), snap_objects=True,
        )
        self.assertEqual(shift_m[0], -0.5)
        self.assertEqual(guides_m[0], 20.5)

    def test_page_limits_discard_out_of_bounds_targets_and_a4_right_edge_snaps(self):
        page_in = (210 / MM, 297 / MM)
        # Box near right edge of A4 (210 mm): 210 / 5 == 42 exact grid line on right edge.
        panel = _mm_panel((176, 20, 209, 50))
        shift, guides = snap_translation(
            [panel], {0}, (0.2 / MM, 0), page_in, tolerance=(1.5 / MM, 1.5 / MM), snap_grid=True
        )
        self.assertAlmostEqual((209 / MM + shift[0]) * MM, 210.0, places=9)
        self.assertAlmostEqual(guides[0] * MM, 210.0, places=9)

        # Target at 211 mm (1 mm past right edge) would push panel out of page -> discarded.
        shift_bad, guides_bad = snap_box(
            (179, 20, 209, 50), ((181.2, 60, 220, 90),), (0.5, 0), (210, 297),
            tolerance=(1.5, 1.5), snap_objects=True,
        )
        # left=179.5 -> ref left=181.2 gives proposed=2.2 -> right=211.2 > 210 (discarded); right=209.5 -> page=210 (adj=0.5)
        self.assertEqual(shift_bad[0], 1.0)
        self.assertEqual(guides_bad[0], 210.0)

    def test_multi_selection_unit_and_32_panel_snap_speed(self):
        page = (297 / MM, 210 / MM)
        panels = [_mm_panel(((i % 8) * 35 + 5, (i // 8) * 48 + 5, (i % 8) * 35 + 30, (i // 8) * 48 + 42))
                  for i in range(32)]
        # Multi-selection {0, 1} snaps as a single enclosing box against remaining 30 panels + grid.
        selected = {0, 1}
        t0 = time.perf_counter()
        for step in range(100):
            shift, _ = snap_translation(
                panels, selected, ((step % 10) * 0.2 / MM, (step % 5) * 0.2 / MM),
                page, tolerance=(1.5 / MM, 1.5 / MM), snap_grid=True, snap_objects=True,
            )
            self.assertEqual(len(shift), 2)
        elapsed_ms = (time.perf_counter() - t0) * 1000 / 100
        self.assertLess(elapsed_ms, 5.0)


if __name__ == "__main__":
    unittest.main()
