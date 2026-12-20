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
        slots = venue_blocks({"date": "2026-12-31", "time": "23:30", "zone": "America/Toronto"}, 5)
        self.assertEqual((slots[-1]["date"], slots[-1]["time"]), ("2027-01-01", "01:30"))
        self.assertEqual(slots[-1]["instant"] - slots[0]["instant"], 7200)

    def test_clock_changes_keep_uncertain_slots_out_of_the_export(self):
        for date, time in [("2026-03-08", "01:30"), ("2026-11-01", "00:30")]:
            slots = venue_blocks(dict(date=date, time=time, zone="America/Toronto"))
            self.assertEqual([s["instant"] is None for s in slots], [False, True, True, False])
