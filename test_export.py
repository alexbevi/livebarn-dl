import json
from unittest import TestCase

from export import block_streams


class BlockTest(TestCase):
    def test_audio_cannot_fill_missing_video(self):
        def probe(seconds):
            return json.dumps({"streams": [
                {"codec_type": "audio", "duration": "1800"},
                {"codec_type": "video", "duration": seconds},
            ]})

        with self.assertRaisesRegex(ValueError, "half-hour"):
            block_streams(probe("1720"))
        self.assertEqual(block_streams(probe("1799.9")), block_streams(probe("1800")))

    def test_join_uses_downloaded_chunk_lengths(self):
        from pathlib import Path
        from export import playlist

        manifest = playlist([Path("a.mp4"), Path("b.mp4")], 1250, [6000, 8000])
        self.assertEqual(manifest.splitlines(), [
            "file 'a.mp4'", "inpoint 1.25", "duration 4.75", "file 'b.mp4'", "duration 8.0"])
