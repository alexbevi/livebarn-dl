from unittest import TestCase

from recordings import pieces_in_slot


class SplitRecordingTest(TestCase):
    def test_keeps_both_pieces_and_the_reported_gap(self):
        slot = dict(date="2026-12-19", time="18:00", zone="US/Eastern", camera="Auto")
        first = dict(beginDate="2026-12-19T17:59:56.562-05:00[US/Eastern]",
                     duration=393508, feedModeId=5, url="https://cdn.livebarn.com/first")
        second = dict(beginDate="2026-12-19T18:06:35.639-05:00[US/Eastern]",
                      duration=1399833, feedModeId=5, url="https://cdn.livebarn.com/second")
        wrong_camera = dict(first, feedModeId=4)
        pieces = pieces_in_slot(slot, [second, first, wrong_camera])
        self.assertEqual([piece["start"] for piece in pieces], [-3438, 395639])
        self.assertEqual(pieces[1]["start"] - (pieces[0]["start"] + pieces[0]["duration"]), 5569)
