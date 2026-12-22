"""Pure block-order operations behind the visual series drawing-order dialog."""
import unittest

from trama_qt.series_order import compact_selection, move_blocks


class SeriesOrderOperationTests(unittest.TestCase):
    def test_move_blocks_advances_each_contiguous_block_without_inversion(self):
        keys = list("ABCDEF")
        self.assertEqual(move_blocks(keys, ["B", "D"], 1), list("ACBEDF"))
        self.assertEqual(move_blocks(keys, ["A", "B", "D"], 1), list("CABEDF"))
        self.assertEqual(move_blocks(keys, ["C", "D"], 1), list("ABECDF"))
        self.assertEqual(move_blocks(keys, ["B", "D"], -1), list("BADCEF"))
        self.assertEqual(move_blocks(keys, ["A", "C", "D"], -1), list("ACDBEF"))

    def test_move_blocks_keeps_boundaries_and_empty_selection(self):
        keys = list("ABCDEF")
        self.assertEqual(move_blocks(keys, ["A"], -1), keys)
        self.assertEqual(move_blocks(keys, ["F"], 1), keys)
        self.assertEqual(move_blocks(keys, ["E", "F"], 1), keys)
        self.assertEqual(move_blocks(keys, [], 1), keys)
        self.assertEqual(move_blocks(keys, keys, 1), keys)
        self.assertEqual(move_blocks(keys, keys, -1), keys)

    def test_compact_selection_at_both_edges_preserves_relative_order(self):
        keys = list("ABCDEF")
        self.assertEqual(compact_selection(keys, ["B", "D"], 0), list("BDACEF"))
        self.assertEqual(compact_selection(keys, ["B", "D"], 1), list("ACEFBD"))
        self.assertEqual(compact_selection(keys, ["B", "C"], 0), list("BCADEF"))
        self.assertEqual(compact_selection(keys, ["A", "B"], 0), keys)
        self.assertEqual(compact_selection(keys, ["E", "F"], 1), keys)
        self.assertEqual(compact_selection(keys, keys, 0), keys)
        self.assertEqual(compact_selection(keys, [], 1), keys)


if __name__ == "__main__":
    unittest.main()
