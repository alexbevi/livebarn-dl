from unittest import TestCase

from downloads import selection_progress
from recordings import BLOCK_MS


class SelectionProgressTest(TestCase):
    def test_partial_ends_are_weighted_by_selected_duration(self):
        start, stop = BLOCK_MS - 1000, 2 * BLOCK_MS + 1000
        self.assertEqual(selection_progress(start, stop, 0, 0), 0)
        self.assertAlmostEqual(selection_progress(start, stop, 0, 1), 1000 / (BLOCK_MS + 2000))
        self.assertAlmostEqual(selection_progress(start, stop, 1, 0.5), 0.5)
        self.assertEqual(selection_progress(start, stop, 2, 1), 1)
        self.assertEqual(selection_progress(start, stop, 3, 0), 1)
