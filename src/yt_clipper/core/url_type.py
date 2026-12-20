"""Offline, best-effort classification of a pasted media URL.

The answer is a hint, never a verdict. It exists so a caller can react *before*
any network call (show a playlist placeholder, reject an obviously incomplete
command line). Whether a URL really is one video or a playlist is decided by the
extractor, once it has run, from the shape of its result.

  URL_TYPE_VIDEO     certainly a single video
  URL_TYPE_PLAYLIST  certainly a playlist
  URL_TYPE_UNKNOWN   cannot be told offline - ask the extractor

"Unknown" is a normal answer, not an error: it is what every site without a
recognisable URL scheme gets, so callers must treat it as "decide after
extraction" and never as "unsupported".
"""

from yt_clipper.core.playlist_utils import detect_youtube_url_type

URL_TYPE_VIDEO = "video"
URL_TYPE_PLAYLIST = "playlist"
URL_TYPE_UNKNOWN = "unknown"


def detect_url_type(url):
    """Classify `url` offline as video, playlist or unknown."""
    if not isinstance(url, str) or not url.strip():
        return URL_TYPE_UNKNOWN
    return detect_youtube_url_type(url)