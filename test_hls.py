from unittest import TestCase

from hls import clip_playlist, media_variant


class PlaylistTest(TestCase):
    url = "https://vod.livebarn.com/auto/index.m3u8"
    data = (b"#EXTM3U\n#EXT-X-TARGETDURATION:600\n"
            b"#EXTINF:600,\n1.ts\n#EXTINF:600,\n2.ts?sig=example\n"
            b"#EXTINF:600,\n3.ts\n#EXT-X-ENDLIST\n")

    def test_only_overlapping_chunks(self):
        clip = clip_playlist(self.data, self.url, 605000, 1200000)
        self.assertEqual((clip.offset, clip.span), (5000, 600000))
        self.assertEqual(clip.data.count(b"#EXTINF"), 1)
        self.assertIn(b"https://vod.livebarn.com/auto/2.ts?sig=example", clip.data)

    def test_refuse_incomplete_and_untrusted_sources(self):
        for data in (self.data.split(b"#EXT-X-ENDLIST")[0],
                     self.data.replace(b"1.ts", b"https://elsewhere.example/1.ts"),
                     self.data.replace(b"600,", b"599,")):
            with self.assertRaises(ValueError):
                clip_playlist(data, self.url, 0, 1000)


class TransferErrorTest(TestCase):
    def test_chunk_denial_hides_signed_url(self):
        from playlist_download import transfer_error

        error = b"[https] HTTP error 403 Forbidden at https://vod.livebarn.com/1.ts?sig=private"
        self.assertEqual(transfer_error(error, False), "Chunk access denied (HTTP 403).")


    def test_missing_chunk_cannot_pass_with_success_exit(self):
        from playlist_download import transfer_error

        self.assertEqual(transfer_error(b"Failed to open segment 2 of playlist 0", False),
                         "FFmpeg could not download every selected chunk.")
        self.assertEqual(transfer_error(b"Non-monotonic DTS; changing to 13009", False), "")


class PartialPlaylistTest(TestCase):
    def test_short_playlists_need_a_matching_preview_duration(self):
        data = (b"#EXTM3U\n#EXT-X-TARGETDURATION:10\n"
                b"#EXTINF:10,\n1.ts\n#EXTINF:10,\n2.ts\n#EXT-X-ENDLIST\n")
        url = "https://vod.livebarn.com/index.m3u8"
        with self.assertRaisesRegex(ValueError, "half-hour"):
            clip_playlist(data, url, 11000, 19000)
        clip = clip_playlist(data, url, 11000, 19000, expected=20000)
        self.assertEqual((clip.data.count(b"#EXTINF"), clip.offset, clip.span), (1, 1000, 10000))
        with self.assertRaisesRegex(ValueError, "changed since preview"):
            clip_playlist(data, url, 11000, 19000, expected=24000)


    def test_export_can_clip_a_short_recording_to_available_time(self):
        data = b"#EXTM3U\n#EXT-X-TARGETDURATION:20\n#EXTINF:20,\n1.ts\n#EXT-X-ENDLIST\n"
        url = "https://vod.livebarn.com/index.m3u8"
        clip = clip_playlist(data, url, 3000, 1800000, expected=None)
        self.assertEqual((clip.offset, clip.span, clip.length, clip.available), (3000, 20000, 17000, 20000))


class MasterPlaylistTest(TestCase):
    def test_uses_a_livebarn_rendition_without_following_other_hosts(self):
        data = (b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1000\nvideo.m3u8\n"
                b"#EXT-X-STREAM-INF:BANDWIDTH=2000\nhttps://elsewhere.example/video.m3u8\n")
        self.assertEqual(media_variant(data, "https://vod.livebarn.com/master.m3u8"),
                         "https://vod.livebarn.com/video.m3u8")
