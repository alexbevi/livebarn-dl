"""Limit a completed LiveBarn media playlist to chunks touching the cut."""
from math import isfinite
from urllib.parse import urlsplit

import m3u8

from recordings import BLOCK_MS


def trusted(url):
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and (parsed.hostname or "").endswith(".livebarn.com")
            and not parsed.username and not any(c in url for c in "\r\n"))


def clip_playlist(data, url, start, stop, *, expected=BLOCK_MS):
    try:
        playlist = m3u8.loads(data.decode("utf-8-sig"), uri=url)
    except Exception as exc:
        raise ValueError("Cannot read the media playlist.") from exc
    if not playlist.is_endlist or not playlist.segments or playlist.is_variant:
        raise ValueError("A completed media playlist is required.")
    elapsed = 0.0
    first = None
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", f"#EXT-X-TARGETDURATION:{playlist.target_duration}"]
    for segment in playlist.segments:
        if (segment.key or segment.init_section or segment.byterange or segment.gap_tag
                or not isfinite(segment.duration) or segment.duration <= 0):
            raise ValueError("Unsupported or incomplete media playlist.")
        begin = round(elapsed * 1000)
        elapsed += segment.duration
        end = round(elapsed * 1000)
        if end <= start or begin >= stop:
            continue
        if not trusted(segment.absolute_uri):
            raise ValueError("Unexpected video host.")
        if first is None:
            first = begin
        if segment.discontinuity:
            lines.append("#EXT-X-DISCONTINUITY")
        lines.extend([f"#EXTINF:{segment.duration},", segment.absolute_uri])
        last = end
    if abs(elapsed * 1000 - expected) > 1000:
        raise ValueError("Video is not a full half-hour block." if expected == BLOCK_MS
                         else "Playlist duration changed since preview.")
    if first is None or stop > round(elapsed * 1000) + 1000:
        raise ValueError("Selection exceeds the available recording.")
    lines.append("#EXT-X-ENDLIST")
    return ("\n".join(lines) + "\n").encode(), start - first, last - first
