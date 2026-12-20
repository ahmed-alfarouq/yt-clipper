"""Offline URL classification is source-agnostic (All Clipper, step 2).

`detect_url_type` is a hint, not a verdict: YouTube URLs are classified, and
every other address is "unknown" - meaning "ask the extractor", never
"unsupported". These tests pin that contract and the one behaviour that
depends on it: the CLI no longer refuses an unclassifiable URL before the
extractor has looked at it.

Run with:  python -m pytest tests -q
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401  (puts src/ on the import path)
from helpers import (
    DownloadCallRecorder,
    flat_playlist,
    playlist_entry,
    run_cli,
    single_video_result,
)

from yt_clipper.core import downloader
from yt_clipper.core.playlist_utils import detect_youtube_url_type
from yt_clipper.core.url_type import (
    URL_TYPE_PLAYLIST,
    URL_TYPE_UNKNOWN,
    URL_TYPE_VIDEO,
    detect_url_type,
)

YOUTUBE_VIDEO_URL = "https://www.youtube.com/watch?v=abcdefghijk"
YOUTUBE_PLAYLIST_URL = "https://www.youtube.com/playlist?list=PLURLTYPE000"
OTHER_SITE_VIDEO_URL = "https://vimeo.com/123456789"
OTHER_SITE_PLAYLIST_URL = "https://vimeo.com/showcase/987654"
DIRECT_FILE_URL = "https://cdn.example.com/media/clip.mp4"
HLS_URL = "https://cdn.example.com/live/stream.m3u8"


class TestDetectUrlType(unittest.TestCase):
    def test_1_the_three_answers_keep_their_established_spellings(self):
        self.assertEqual(URL_TYPE_VIDEO, "video")
        self.assertEqual(URL_TYPE_PLAYLIST, "playlist")
        self.assertEqual(URL_TYPE_UNKNOWN, "unknown")

    def test_2_youtube_urls_are_classified_as_before(self):
        self.assertEqual(detect_url_type(YOUTUBE_VIDEO_URL), URL_TYPE_VIDEO)
        self.assertEqual(detect_url_type(YOUTUBE_PLAYLIST_URL), URL_TYPE_PLAYLIST)

    def test_3_other_sites_are_unknown_not_unsupported(self):
        for url in (OTHER_SITE_VIDEO_URL, OTHER_SITE_PLAYLIST_URL,
                    DIRECT_FILE_URL, HLS_URL):
            with self.subTest(url=url):
                self.assertEqual(detect_url_type(url), URL_TYPE_UNKNOWN)

    def test_4_empty_or_non_text_input_is_unknown(self):
        for value in ("", "   ", None, 42, b"https://vimeo.com/1"):
            with self.subTest(value=value):
                self.assertEqual(detect_url_type(value), URL_TYPE_UNKNOWN)

    def test_5_it_agrees_with_the_youtube_classifier_where_that_knows_the_answer(self):
        for url in (YOUTUBE_VIDEO_URL, YOUTUBE_PLAYLIST_URL,
                    "https://youtu.be/abcdefghijk"):
            with self.subTest(url=url):
                self.assertEqual(detect_url_type(url), detect_youtube_url_type(url))


class TestCliWithAnUnclassifiableUrl(unittest.TestCase):
    """The CLI hands URLs it cannot classify to the extractor instead of refusing."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ytclip-urltype-"))
        self.output = str(self.tmp / "clip.mp4")

    def test_1_a_range_clips_a_single_video_from_any_site(self):
        result = single_video_result(OTHER_SITE_VIDEO_URL)
        recorder = DownloadCallRecorder()
        with mock.patch.object(downloader, "expand_playlist", return_value=result), \
                recorder.patch():
            code, _, err = run_cli([OTHER_SITE_VIDEO_URL, "00:10", "00:40", "-o", self.output])
        self.assertEqual(code, 0, err)
        self.assertEqual(recorder.urls, [OTHER_SITE_VIDEO_URL])
        self.assertEqual(recorder.ranges, [(10.0, 40.0)])

    def test_2_no_range_is_not_refused_before_the_extractor_has_looked(self):
        result = single_video_result(OTHER_SITE_VIDEO_URL)
        recorder = DownloadCallRecorder()
        with mock.patch.object(downloader, "expand_playlist", return_value=result) as expand, \
                recorder.patch():
            run_cli([OTHER_SITE_VIDEO_URL, "-o", self.output])
        expand.assert_called_once_with(OTHER_SITE_VIDEO_URL)
        self.assertEqual(recorder.calls, [])

    def test_3_no_range_on_a_single_video_is_still_a_usage_error_afterwards(self):
        """Never download a single video in full because its URL was unclassifiable."""
        result = single_video_result(OTHER_SITE_VIDEO_URL)
        recorder = DownloadCallRecorder()
        with mock.patch.object(downloader, "expand_playlist", return_value=result), \
                recorder.patch():
            code, _, err = run_cli([OTHER_SITE_VIDEO_URL, "-o", self.output])
        self.assertEqual(code, 2)
        self.assertIn("start and end times are required for a single video", err)
        self.assertEqual(recorder.calls, [])

    def test_4_no_range_on_a_playlist_downloads_every_video_in_full(self):
        entries = [playlist_entry("one"), playlist_entry("two")]
        recorder = DownloadCallRecorder()
        with mock.patch.object(downloader, "expand_playlist",
                               return_value=flat_playlist(entries)), \
                recorder.patch():
            code, out, err = run_cli([OTHER_SITE_PLAYLIST_URL, "-o", str(self.tmp)])
        self.assertEqual(code, 0, err)
        self.assertEqual(recorder.ranges, [(None, None), (None, None)])
        self.assertIn("2 succeeded", out)

    def test_5_a_known_single_youtube_video_still_fails_fast(self):
        recorder = DownloadCallRecorder()
        with mock.patch.object(downloader, "expand_playlist") as expand, recorder.patch():
            code, _, err = run_cli([YOUTUBE_VIDEO_URL, "-o", self.output])
        self.assertEqual(code, 2)
        self.assertIn("start and end times are required unless using --list-formats", err)
        expand.assert_not_called()


if __name__ == "__main__":
    unittest.main()