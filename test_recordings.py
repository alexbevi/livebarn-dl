from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from recordings import recordings, selection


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
