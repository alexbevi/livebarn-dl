"""Limit a completed LiveBarn media playlist to chunks touching the cut."""
from dataclasses import dataclass
from math import isfinite
from urllib.parse import urlsplit

import m3u8

from recordings import BLOCK_MS


def trusted(url):
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    return (parsed.scheme == "https" and (parsed.hostname or "").endswith(".livebarn.com")
            and not parsed.username and not any(c in url for c in "\r\n"))


@dataclass(frozen=True)
class PlaylistClip:
    data: bytes
    offset: int
    span: int
    length: int
    available: int


def parse_playlist(data, url):
    try:
        return m3u8.loads(data.decode("utf-8-sig"), uri=url)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Cannot read the media playlist.") from exc


def media_variant(data, url):
    if b"#EXT-X-STREAM-INF:" not in data:
        return None
    playlist = parse_playlist(data, url)
    if not playlist.is_variant:
        return None
    variants = [entry for entry in playlist.playlists if trusted(entry.absolute_uri)]
    if not variants:
        raise ValueError("No LiveBarn media rendition in the playlist.")
    return max(variants, key=lambda entry: entry.stream_info.bandwidth or 0).absolute_uri


def clip_playlist(data, url, start, stop, *, expected=BLOCK_MS):
    playlist = parse_playlist(data, url)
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
    available = round(elapsed * 1000)
    if expected is not None and abs(available - expected) > 1000:
        raise ValueError("Video is not a full half-hour block." if expected == BLOCK_MS
                         else "Playlist duration changed since preview.")
    length = min(stop, available) - start
    if first is None or length <= 0:
        raise ValueError("Selection starts after the available recording.")
    lines.append("#EXT-X-ENDLIST")
    return PlaylistClip(("\n".join(lines) + "\n").encode(), start - first, last - first, length, available)
