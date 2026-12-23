"""A stream entry that lacks a field does not lose the search."""
import pytest

from tunein import TuneIn, TuneInError


class Reply:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        pass

    def json(self):
        return {"head": {"status": "200"}, "body": self.body}


class Site:
    def post(self, url, **kwargs):
        return self.get(url)

    def get(self, url, **kwargs):
        if "Tune.ashx" in url:
            return Reply([{"bitrate": 1}, {"url": "http://a"},
                          {"url": "http://b", "media_type": "mp3"}])
        return Reply([{"type": "audio", "item": "station", "text": "X",
                       "URL": "http://opml.invalid/Tune.ashx?id=s1"}])


def test_a_bad_stream_entry_is_left_out():
    found = list(TuneIn.search("x", session=Site(), enrich=False))
    assert [(s.stream, s.media_type) for s in found] == [("http://a", None), ("http://b", "mp3")]


class NoUrl(Site):
    def get(self, url, **kwargs):
        if "Tune.ashx" in url:
            return Reply([{"bitrate": 1}, {"url": ""}])
        return super().get(url)


def test_a_search_with_no_playable_stream_raises():
    with pytest.raises(TuneInError, match="url"):
        list(TuneIn.search("x", session=NoUrl(), enrich=False))
