from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from recordings import recordings, selection, venue_blocks


class SelectionTest(TestCase):
    def test_half_open_end_stops_before_missing_camera(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            first = folder / "2026-12-19_23-30_Auto.mp4"
            first.touch()
            (folder / "2026-12-20_00-00_Panoramic.mp4").touch()
            blocks = recordings(folder)
            self.assertEqual(selection(blocks, "Auto", 300000, 1800000), ([first.resolve()], 300000))
            with self.assertRaisesRegex(ValueError, "Auto missing at 00:00"):
                selection(blocks, "Auto", 300000, 1800001)

    def test_five_block_window_across_midnight(self):
        slots = venue_blocks({"date": "2026-12-31", "time": "23:30"}, 5)
        self.assertEqual(slots[-1], {"date": "2027-01-01", "time": "01:30"})
