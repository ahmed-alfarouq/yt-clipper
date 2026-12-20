"""Playlist extraction only applies YouTube's quirks to YouTube (All Clipper, step 3).

`expand_playlist` rebuilds a watch URL from a bare id, resolves thin entries with
a full extraction, and falls back to an i.ytimg.com thumbnail. Those exist
because of how YouTube lists videos. They must switch off for a site yt-dlp has
named as something else, and stay exactly as they were for YouTube and for a
source yt-dlp did not identify.

Run with:  python -m pytest tests -q
"""

import unittest

import helpers  # noqa: F401  (puts src/ on the import path)
from helpers import patch_youtube_dl

from yt_clipper.core import downloader

OTHER_PLAYLIST_URL = "https://vimeo.com/showcase/123456"
YOUTUBE_PLAYLIST_URL = "https://www.youtube.com/playlist?list=PLSITEAWARE0"


def playlist_info(entries, extractor_key=None, title="A list"):
    info = {"_type": "playlist", "title": title, "entries": entries}
    if extractor_key is not None:
        info["extractor_key"] = extractor_key
    return info


def expand(url, script):
    """expand_playlist(url) against a scripted yt-dlp; returns (result, urls asked)."""
    patcher, calls = patch_youtube_dl(script)
    with patcher:
        result = downloader.expand_playlist(url)
    return result, calls


class TestIsKnownOtherSite(unittest.TestCase):
    def test_1_only_a_named_non_youtube_extractor_counts(self):
        for key in ("Vimeo", "Generic", "TikTok", " twitch:vod "):
            with self.subTest(key=key):
                self.assertTrue(downloader._is_known_other_site(key))

    def test_2_youtube_extractors_do_not_count(self):
        for key in ("Youtube", "YoutubeTab", "youtube:tab", "YoutubeYtBe"):
            with self.subTest(key=key):
                self.assertFalse(downloader._is_known_other_site(key))

    def test_3_an_unidentified_source_is_not_another_site(self):
        for key in (None, "", "   ", 0):
            with self.subTest(key=key):
                self.assertFalse(downloader._is_known_other_site(key))


class TestThinEntries(unittest.TestCase):
    """An entry that proves nothing either way (classifies UNKNOWN)."""

    def test_1_another_site_keeps_them_without_a_round_trip_per_entry(self):
        entries = [{"url": "https://vimeo.com/1"}, {"url": "https://vimeo.com/2"}]
        result, calls = expand(OTHER_PLAYLIST_URL, {
            OTHER_PLAYLIST_URL: playlist_info(entries, extractor_key="VimeoAlbum"),
        })
        self.assertEqual(calls, [OTHER_PLAYLIST_URL])
        self.assertEqual([e["url"] for e in result["entries"]],
                         ["https://vimeo.com/1", "https://vimeo.com/2"])

    def test_2_youtube_still_resolves_them_with_a_full_extraction(self):
        thin_url = "https://www.youtube.com/watch?v=thinvideo01"
        result, calls = expand(YOUTUBE_PLAYLIST_URL, {
            YOUTUBE_PLAYLIST_URL: playlist_info([{"url": thin_url}],
                                                extractor_key="YoutubeTab"),
            thin_url: {"id": "thinvideo01", "title": "Resolved title",
                       "duration": 90, "channel": "Some channel"},
        })
        self.assertEqual(calls, [YOUTUBE_PLAYLIST_URL, thin_url])
        self.assertEqual(result["entries"][0]["title"], "Resolved title")

    def test_3_an_unidentified_source_still_resolves_them(self):
        thin_url = "https://www.youtube.com/watch?v=thinvideo02"
        _, calls = expand(YOUTUBE_PLAYLIST_URL, {
            YOUTUBE_PLAYLIST_URL: playlist_info([{"url": thin_url}]),
            thin_url: {"id": "thinvideo02", "title": "T", "duration": 5},
        })
        self.assertEqual(calls, [YOUTUBE_PLAYLIST_URL, thin_url])


class TestBareIds(unittest.TestCase):
    def test_1_another_site_skips_an_id_instead_of_inventing_a_youtube_link(self):
        entries = [
            {"id": "x1", "title": "Only an id"},
            {"url": "https://vimeo.com/2", "title": "Has a link"},
        ]
        result, _ = expand(OTHER_PLAYLIST_URL, {
            OTHER_PLAYLIST_URL: playlist_info(entries, extractor_key="VimeoAlbum"),
        })
        self.assertEqual([e["url"] for e in result["entries"]], ["https://vimeo.com/2"])

    def test_2_an_entry_naming_youtube_gets_a_watch_url_even_in_another_sites_list(self):
        entries = [{"id": "abc123", "ie_key": "Youtube", "title": "Embedded"}]
        result, _ = expand("https://blog.example.com/page", {
            "https://blog.example.com/page": playlist_info(entries, extractor_key="Generic"),
        })
        self.assertEqual(result["entries"][0]["url"],
                         "https://www.youtube.com/watch?v=abc123")

    def test_3_an_unidentified_source_keeps_the_original_youtube_behaviour(self):
        result, _ = expand(YOUTUBE_PLAYLIST_URL, {
            YOUTUBE_PLAYLIST_URL: playlist_info([{"id": "abc123", "title": "T"}]),
        })
        self.assertEqual(result["entries"][0]["url"],
                         "https://www.youtube.com/watch?v=abc123")


class TestThumbnailFallback(unittest.TestCase):
    ENTRY = {"id": "vid1", "url": "https://vimeo.com/vid1", "title": "T"}

    def test_1_another_site_has_no_invented_youtube_thumbnail(self):
        result, _ = expand(OTHER_PLAYLIST_URL, {
            OTHER_PLAYLIST_URL: playlist_info([self.ENTRY], extractor_key="VimeoAlbum"),
        })
        self.assertIsNone(result["entries"][0]["thumbnail"])

    def test_2_youtube_keeps_its_thumbnail_fallback(self):
        result, _ = expand(YOUTUBE_PLAYLIST_URL, {
            YOUTUBE_PLAYLIST_URL: playlist_info([self.ENTRY], extractor_key="YoutubeTab"),
        })
        self.assertEqual(result["entries"][0]["thumbnail"],
                         "https://i.ytimg.com/vi/vid1/hqdefault.jpg")

    def test_3_a_real_thumbnail_is_used_on_every_site(self):
        entry = dict(self.ENTRY, thumbnail="https://cdn.example.com/t.jpg")
        result, _ = expand(OTHER_PLAYLIST_URL, {
            OTHER_PLAYLIST_URL: playlist_info([entry], extractor_key="VimeoAlbum"),
        })
        self.assertEqual(result["entries"][0]["thumbnail"], "https://cdn.example.com/t.jpg")


class TestExplicitUnavailableStillFilters(unittest.TestCase):
    def test_1_an_explicit_availability_signal_filters_on_another_site(self):
        entries = [
            {"url": "https://vimeo.com/1", "title": "Members only", "availability": "needs_auth"},
            {"url": "https://vimeo.com/2", "title": "Public"},
        ]
        result, _ = expand(OTHER_PLAYLIST_URL, {
            OTHER_PLAYLIST_URL: playlist_info(entries, extractor_key="VimeoAlbum"),
        })
        self.assertEqual([e["url"] for e in result["entries"]], ["https://vimeo.com/2"])


if __name__ == "__main__":
    unittest.main()