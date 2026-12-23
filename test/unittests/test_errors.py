"""A failed request is not "no match"; the transport variable and empty subtitles. No network."""
import json
import logging
import sys
from unittest.mock import patch

import pytest
import requests

import tunein
from tunein import TuneIn, TuneInError
from tunein.cli import main


def reply(body, status=200):
    resp = requests.Response()
    resp.status_code, resp.encoding = status, "utf-8"
    resp._content = json.dumps(body).encode()
    return resp


def entry(name, **extra):
    return {"type": "audio", "item": "station", "text": name, "URL": f"http://opml.example/Tune.ashx?id={name}", **extra}


STREAM = {"body": [{"url": "http://stream", "bitrate": 128, "media_type": "mp3"}]}


class Session:
    def __init__(self, stations, broken=(), error=None, found=None):
        self.stations, self.broken, self.error = stations, broken, error
        self.found = found if found is not None else {"body": stations}

    def post(self, url, **kwargs):
        return reply(self.found)

    def get(self, url, **kwargs):
        if any(f"id={name}&" in url for name in self.broken):
            if self.error:
                raise self.error
            return reply({}, 500)
        return reply(STREAM)


ERRORS = [None, requests.ConnectionError("down")]


@pytest.mark.parametrize("error", ERRORS, ids=["500", "network"])
def test_when_every_stream_request_fails_it_raises(error):
    session = Session([entry("a"), entry("b")], broken=("a", "b"), error=error)
    with pytest.raises(requests.RequestException):
        TuneIn.search("x", session=session)


@pytest.mark.parametrize("error", ERRORS, ids=["500", "network"])
def test_when_one_stream_request_fails_the_rest_is_given_and_logged(error, caplog):
    session = Session([entry("a"), entry("b")], broken=("a",), error=error)
    with caplog.at_level(logging.WARNING):
        assert [s.artist for s in TuneIn.search("x", session=session)] == ["b"]
    assert "'a'" in caplog.text


@pytest.mark.parametrize("found", [{"error": "down"}, {"head": {"status": "400", "fault": "x"}, "body": []}],
                         ids=["shape", "status"])
@pytest.mark.parametrize("call", [lambda s: TuneIn.search("x", session=s), lambda s: TuneIn.featured(session=s)],
                         ids=["search", "featured"])
def test_another_reply_raises(call, found):
    with pytest.raises(TuneInError):
        call(Session([], found=found))


def test_no_station_is_an_empty_list():
    assert TuneIn.search("x", session=Session([])) == []
    assert TuneIn.featured(session=Session([])) == []


@pytest.mark.parametrize("call", [lambda: TuneIn.search("x"), lambda: TuneIn.featured(),
                                  lambda: TuneIn.get_stream_urls("http://opml.example/Tune.ashx?id=a")],
                         ids=["search", "featured", "streams"])
def test_the_transport_variable_applies_without_a_session(call, monkeypatch):
    session = Session([])
    monkeypatch.setenv("TUNEIN_TRANSPORT", "curl_cffi")
    monkeypatch.setattr(tunein, "default_session", lambda: session)
    with patch("tunein.requests.get", side_effect=AssertionError), \
            patch("tunein.requests.post", side_effect=AssertionError):
        call()


@pytest.mark.parametrize("fmt", ["table", "json"])
def test_the_command_line_prints_a_station_without_a_subtitle(fmt, monkeypatch, capsys):
    session = Session([entry("a")])
    monkeypatch.setattr(sys, "argv", ["tunein", "search", "x", "-f", fmt])
    with patch("tunein.requests.post", session.post), patch("tunein.requests.get", session.get):
        main()
    assert "a" in capsys.readouterr().out


def test_a_stream_without_a_bit_rate_is_kept():
    class NoBitrate(Session):
        def get(self, url, **kwargs):
            return reply({"body": [{"url": "http://stream", "media_type": "mp3"}]})

    assert [s.bit_rate for s in TuneIn.search("x", session=NoBitrate([entry("a")]))] == [None]


def test_the_cli_sorts_equal_matches_when_one_has_no_bit_rate(monkeypatch, capsys):
    stations = [tunein.TuneInStation({"title": "a", "artist": "x", "bitrate": rate, "query": "x"})
                for rate in (None, 128)]
    monkeypatch.setattr(TuneIn, "search", lambda self, query: stations)
    monkeypatch.setattr(sys, "argv", ["tunein", "search", "x", "--format", "json"])
    main()
    assert [s["bit_rate"] for s in json.loads(capsys.readouterr().out)] == [128, None]
