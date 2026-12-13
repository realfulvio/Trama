"""Engine tests for dendrogram branch topology mapping, hit-testing, and screen-only highlighting."""

from __future__ import annotations

from copy import deepcopy
from io import BytesIO
import unittest
from unittest.mock import patch

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
import numpy as np
import pandas as pd

from analisi.analysis_chain import RESULT_CONTEXT
from analisi.dendrogram_branch import (
    HIGHLIGHT_GID,
    ScreenOnlyLineCollection,
    figure_dendrograms,
    has_explorable_dendrogram,
    hit_test_figure,
)
from analisi.hierarchical_style import apply_hierarchical_style, describe_hierarchical_topology
from analisi.hierarchical_workbench import (
    HIERARCHY_GRAPH,
    SCALE_AVAILABLE,
    hierarchy_graph,
    hierarchical_result,
)
from analisi.leaf_order import FIELD as LEAF_ORDERING, OPTIMAL
from analisi.worksheet_column_identity import COLUMN_IDS
from analisi.worksheet_row_identity import ROW_SPANS


def _attach_identities(frame: pd.DataFrame, uid: str = "sheet-1") -> pd.DataFrame:
    df = frame.copy()
    df.attrs["dataset_uid"] = uid
    df.attrs[ROW_SPANS] = (("0", 0, len(df)),)
    df.attrs[COLUMN_IDS] = {col: f"col-{i}" for i, col in enumerate(df.columns)}
    return df


def _rows_frame() -> pd.DataFrame:
    return _attach_identities(
        pd.DataFrame({
            "ID": ["r1", "r2", "r3", "r4", "r5", "r6"],
            "Etichetta": ["Duplicata", "Duplicata", "P3", "P4", "P5", "P6"],
            "X": [0.0, 1.0, 7.0, 9.0, 16.0, 19.0],
        }),
        uid="rows-sheet",
    )


def _columns_frame() -> pd.DataFrame:
    return _attach_identities(
        pd.DataFrame({
            "ID": ["r1", "r2", "r3", "r4", "r5", "r6"],
            "Misura 1": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
            "Misura 2": [1.25, 2.25, 3.25, 4.25, 5.25, 6.25],
            "Lontana 1": [10.0, 20.0, 30.0, 40.0, 50.0, 60.0],
            "Lontana 2": [11.0, 21.0, 31.0, 41.0, 51.0, 61.0],
        }),
        uid="cols-sheet",
    )


def _render(figure: Figure) -> FigureCanvasAgg:
    canvas = FigureCanvasAgg(figure)
    canvas.draw()
    return canvas


class DendrogramBranchEngineTests(unittest.TestCase):
    def test_rows_merge_node_maps_leaves_duplicate_captions_and_crosses_cut(self):
        frame = _rows_frame()
        options = {
            "Variables": ["X"],
            "Direction": "Rows",
            "Scale columns": "None",
            "Scale rows": "None",
            "Distance": "euclidean",
            "Linkage": "single",
            "Row cut": "Count",
            "Clusters": 3,
            "Graph output": "Dendrogram",
            "Dendrogram orientation": "Vertical",
            "Observation labels": "Etichetta",
            SCALE_AVAILABLE: True,
        }
        result = hierarchical_result(frame, options)
        _render(result.figure)
        self.assertTrue(has_explorable_dendrogram(result.figure))
        topos = figure_dendrograms(result.figure)
        self.assertEqual(list(topos), ["row"])
        topo = topos["row"]

        # Merge 0 joins r1 and r2 at distance 1.0; click on crossbar away from T-junction.
        seg0 = topo.segments[0]
        target_x = 0.25 * seg0[1, 0] + 0.75 * seg0[2, 0]
        target_y = seg0[1, 1]
        px, py = topo.axes.transData.transform((target_x, target_y))
        with patch("analisi.hierarchical_workbench.hierarchical", side_effect=AssertionError("refit!")):
            hit_topo, candidates = hit_test_figure(topos, px, py)
        self.assertIs(hit_topo, topo)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].merge_index, 0)
        self.assertAlmostEqual(candidates[0].height, 1.0, places=9)
        self.assertEqual(candidates[0].leaf_count, 2)

        info = topo.branch_info(0)
        self.assertEqual(info.axis, "row")
        self.assertEqual(info.leaf_count, 2)
        self.assertAlmostEqual(info.height, 1.0, places=9)
        self.assertFalse(info.crosses_cut)
        self.assertEqual([m.caption for m in info.members], ["Duplicata", "Duplicata"])
        self.assertTrue(all(m.duplicate_caption for m in info.members))
        self.assertEqual([m.source_position for m in info.members], [1, 2])
        self.assertEqual(len({m.source_token for m in info.members}), 2)

        # Root merge crosses the 3-cluster cut and still returns all 6 leaves in visible order.
        root_info = topo.branch_info(topo.root_merge_index())
        self.assertTrue(root_info.crosses_cut)
        self.assertEqual(root_info.leaf_count, 6)
        self.assertEqual([m.source_position for m in root_info.members], [idx + 1 for idx in topo.leaf_order])

    def test_horizontal_optimal_order_and_inverted_scales(self):
        frame = _rows_frame()
        options = {
            "Variables": ["X"],
            "Direction": "Rows",
            "Scale columns": "None",
            "Scale rows": "None",
            "Distance": "euclidean",
            "Linkage": "single",
            LEAF_ORDERING: OPTIMAL,
            "Row cut": "No cut",
            "Graph output": "Dendrogram",
            "Dendrogram orientation": "Horizontal",
            "Observation labels": "Etichetta",
            SCALE_AVAILABLE: True,
        }
        result = hierarchical_result(frame, options)
        _render(result.figure)
        topo = figure_dendrograms(result.figure)["row"]
        self.assertTrue(topo.horizontal)

        # Reverse the distance axis via hierarchical style and verify hit-testing still works.
        apply_hierarchical_style(result.figure, {"row": {"distance": {"reversed": True}}})
        _render(result.figure)
        merge_idx = int(np.argmin(np.abs(topo.merge_heights - 1.0)))
        seg = topo.segments[merge_idx]
        # Horizontal: col 0 is distance, col 1 is leaf coordinate.
        target = (seg[1, 0], 0.25 * seg[1, 1] + 0.75 * seg[2, 1])
        px, py = topo.axes.transData.transform(target)
        candidates = topo.hit_test(px, py)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].merge_index, merge_idx)
        info = topo.branch_info(merge_idx)
        self.assertEqual(info.leaf_count, 2)
        self.assertEqual(set(m.source_position for m in info.members), {1, 2})

        # Invert the leaf axis too: visible reading order flips accordingly.
        before_order = [m.source_position for m in info.members]
        topo.axes.invert_yaxis()
        _render(result.figure)
        self.assertTrue(topo.is_leaf_axis_reversed())
        flipped = topo.branch_info(merge_idx)
        self.assertEqual([m.source_position for m in flipped.members], list(reversed(before_order)))

    def test_columns_main_and_linked_dendrogram(self):
        frame = _columns_frame()
        options = {
            "Variables": ["Misura 1", "Misura 2", "Lontana 1", "Lontana 2"],
            "Direction": "Columns",
            "Scale columns": "None",
            "Scale rows": "None",
            "Distance": "euclidean",
            "Linkage": "single",
            "Column cut": "Count",
            "Column clusters": 2,
            "Graph output": "Dendrogram",
            SCALE_AVAILABLE: True,
        }
        result = hierarchical_result(frame, options)
        _render(result.figure)
        topo = figure_dendrograms(result.figure)["column"]
        info = topo.branch_info(0)
        self.assertEqual(info.axis, "column")
        self.assertEqual([m.source_name for m in info.members], ["Misura 1", "Misura 2"])
        self.assertEqual([m.caption for m in info.members], ["Misura 1", "Misura 2"])

        # Linked Hierarchy graph with Horizontal orientation preserves column topology.
        merges = result.tables["Merges"].copy()
        merges.attrs[RESULT_CONTEXT] = result.table_contexts["Merges"]
        linked = hierarchy_graph(merges, {"Graph output": "Dendrogram", "Dendrogram orientation": "Horizontal"})
        _render(linked.figure)
        linked_topo = figure_dendrograms(linked.figure)["column"]
        self.assertTrue(linked_topo.horizontal)
        linked_info = linked_topo.branch_info(0)
        self.assertEqual([m.source_name for m in linked_info.members], ["Misura 1", "Misura 2"])

    def test_zero_length_branch_and_nearby_junction_candidates(self):
        frame = _attach_identities(
            pd.DataFrame({
                "ID": ["z1", "z2", "p3", "p4"],
                "X": [0.0, 0.0, 5.0, 12.0],
            }),
            uid="zero-sheet",
        )
        options = {
            "Variables": ["X"],
            "Direction": "Rows",
            "Scale columns": "None",
            "Scale rows": "None",
            "Distance": "euclidean",
            "Linkage": "single",
            "Row cut": "No cut",
            "Graph output": "Dendrogram",
            "Observation labels": "ID",
            SCALE_AVAILABLE: True,
        }
        result = hierarchical_result(frame, options)
        _render(result.figure)
        topo = figure_dendrograms(result.figure)["row"]
        self.assertEqual(topo.merge_heights[0], 0.0)

        # Click along the zero-length crossbar away from leaves and junction -> hits only merge 0.
        seg0 = topo.segments[0]
        pt = (0.3 * seg0[1, 0] + 0.7 * seg0[2, 0], 0.0)
        px, py = topo.axes.transData.transform(pt)
        cands = topo.hit_test(px, py)
        self.assertEqual([c.merge_index for c in cands], [0])
        self.assertEqual(topo.branch_info(0).height, 0.0)
        self.assertEqual([m.caption for m in topo.branch_info(0).members], ["z1", "z2"])

        # Click right at the T-junction (midpoint of merge 0 where parent leg attaches) -> both candidates ordered.
        mid = (0.5 * (seg0[1, 0] + seg0[2, 0]), 0.0)
        jx, jy = topo.axes.transData.transform(mid)
        junction_cands = topo.hit_test(jx, jy)
        self.assertGreaterEqual(len(junction_cands), 2)
        self.assertEqual(junction_cands[0].merge_index, 0)
        self.assertAlmostEqual(junction_cands[0].height, 0.0)
        self.assertEqual(junction_cands[0].leaf_count, 2)
        self.assertGreater(junction_cands[1].height, 0.0)
        self.assertGreater(junction_cands[1].leaf_count, 2)

    def test_hidden_tree_non_native_figure_and_screen_only_collection(self):
        # Non-native / saved-metadata-only figure has no explorable dendrogram.
        bare = Figure()
        bare.add_subplot(111).plot([0, 1], [0, 1])
        self.assertFalse(has_explorable_dendrogram(bare))
        self.assertEqual(figure_dendrograms(bare), {})
        self.assertEqual(describe_hierarchical_topology(bare), {})

        frame = _rows_frame()
        options = {
            "Variables": ["X"],
            "Direction": "Rows",
            "Scale columns": "None",
            "Scale rows": "None",
            "Distance": "euclidean",
            "Linkage": "single",
            "Row cut": "Count",
            "Clusters": 2,
            "Graph output": "Dendrogram",
            SCALE_AVAILABLE: True,
        }
        result = hierarchical_result(frame, options)
        _render(result.figure)
        topo = figure_dendrograms(result.figure)["row"]

        # Screen-only highlight renders on screen canvas, skips savefig, and clears on deepcopy.
        overlay = ScreenOnlyLineCollection(
            topo.subtree_segments(0),
            colors=["#ff00aa"],
            linewidths=[3.0],
            zorder=10,
            gid=HIGHLIGHT_GID,
            label="_nolegend_",
        )
        overlay.set_in_layout(False)
        topo.axes.add_collection(overlay)
        svg = BytesIO()
        result.figure.savefig(svg, format="svg")
        self.assertNotIn(HIGHLIGHT_GID.encode("ascii"), svg.getvalue())
        self.assertNotIn(b"#ff00aa", svg.getvalue())

        copied = deepcopy(result.figure)
        copied_highlights = [c for c in copied.axes[0].collections if c.get_gid() == HIGHLIGHT_GID]
        self.assertTrue(all(not c.get_visible() and len(c.get_segments()) == 0 for c in copied_highlights))

        # Hidden tree cannot be hit-tested.
        apply_hierarchical_style(result.figure, {"row": {"visible": False}})
        _render(result.figure)
        seg0 = topo.segments[0]
        px, py = topo.axes.transData.transform((0.5 * (seg0[1, 0] + seg0[2, 0]), seg0[1, 1]))
        self.assertEqual(topo.hit_test(px, py), [])


if __name__ == "__main__":
    unittest.main()
