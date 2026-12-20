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
