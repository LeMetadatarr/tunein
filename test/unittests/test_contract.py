"""The client contract: the class of each error, and what a caller caught before.

No network. The fuzz changes the saved replies of docs/fixtures with a fixed seed.
"""
import copy
import importlib
import json
import logging
import pickle
import random
from email.utils import formatdate
from pathlib import Path

import pytest
import requests
from harvestkit import testkit

from tunein import TuneIn, TuneInError, TuneInStation

TUNE = "http://opml.radiotime.com/Tune.ashx?id=s1"


def station(name="a", **extra):
    return {"type": "audio", "item": "station", "text": name, "guide_id": "s1",
            "URL": f"http://opml.radiotime.com/Tune.ashx?id={name}", **extra}


STREAM = {"body": [{"url": "http://stream", "bitrate": 128, "media_type": "mp3"}]}


def reply(status=200, content=b"{}", headers=None):
    resp = requests.Response()
    resp.status_code, resp.encoding = status, "utf-8"
    resp.headers.update(headers or {"Content-Type": "application/json"})
    resp._content = content if isinstance(content, bytes) else json.dumps(content).encode()
    return resp


class Session:
    """``found`` answers the list, ``tune`` a stream list, ``describe`` the details."""

    def __init__(self, found=None, tune=STREAM, describe=None):
        self.found = {"body": [station()]} if found is None else found
        self.tune, self.describe = tune, describe or {"body": [{}]}
        self.timeouts, self.sent = [], []

    def _answer(self, answer):
        if isinstance(answer, BaseException):
            raise answer
        return answer if isinstance(answer, requests.Response) else reply(content=answer)

    def post(self, url, data=None, timeout=None):
        self.timeouts.append(timeout)
        self.sent.append((url, data))
        return self._answer(self.found)

    def get(self, url, params=None, timeout=None):
        self.timeouts.append(timeout)
        return self._answer(self.describe if "Describe" in url else self.tune)


CALLS = {
    "search": lambda s, **kw: TuneIn.search("x", session=s, **kw),
    "featured": lambda s, **kw: TuneIn.featured(session=s, **kw),
    "streams": lambda s, **kw: TuneIn.get_stream_urls(TUNE, session=s, **kw),
}


def session_that_answers(call, answer):
    """The answer at the request that each call makes first."""
    if call == "streams":
        return Session(tune=answer)
    return Session(found=answer)


def raised(call, answer):
    with pytest.raises(Exception) as info:
        CALLS[call](session_that_answers(call, answer))
    return info.value


def survives_pickle_and_copy(error):
    for twin in (pickle.loads(pickle.dumps(error)), copy.copy(error), copy.deepcopy(error)):
        assert type(twin) is type(error) and str(twin) == str(error) != ""


@pytest.mark.parametrize("call", CALLS)
def test_the_failures_of_the_testkit(call):
    errors = importlib.import_module("tunein.errors")
    listing = {"body": [station()] if call == "search" else [{"children": [station()]}]}
    with testkit.FakeSite() as site:
        site.reply("/Search.ashx", listing)
        site.reply("/Browse.ashx", listing)
        site.reply("/Tune.ashx", STREAM)
        testkit.check_failures(
            lambda: CALLS[call](site.session(), timeout=site.time_limit),
            errors, site, skip=("404",))


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("cause", [
    requests.ConnectionError, requests.ConnectTimeout, requests.ReadTimeout,
    requests.TooManyRedirects, requests.exceptions.SSLError,
    requests.exceptions.ProxyError, requests.exceptions.ChunkedEncodingError,
    requests.exceptions.ContentDecodingError,
])
def test_a_request_error_is_still_that_error(call, cause):
    first = cause("down http://h/?token=hunter2")
    error = raised(call, first)
    assert type(error).__name__ == "Unavailable"
    assert isinstance(error, TuneInError) and isinstance(error, cause)
    assert error.__cause__ is first
    assert (error.status, error.retry_after, error.response) == (None, None, None)
    assert "hunter2" not in str(error)
    survives_pickle_and_copy(error)


@pytest.mark.parametrize("call", CALLS)
def test_an_error_of_another_transport_is_still_that_error(call):
    class CurlLike(OSError):
        __module__ = "curl_cffi.requests.exceptions"

    first = CurlLike("down")
    error = raised(call, first)
    assert type(error).__name__ == "Unavailable" and isinstance(error, CurlLike)
    assert error.__cause__ is first


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("status, kind, seconds", [
    (401, "AccessDenied", None), (403, "AccessDenied", None), (404, "Unavailable", None),
    (408, "Unavailable", None), (429, "Unavailable", 120.0), (500, "Unavailable", None),
    (503, "Unavailable", 120.0),
])
def test_an_http_error(call, status, kind, seconds):
    answer = reply(status, headers={"Retry-After": "120", "Content-Type": "application/json"})
    error = raised(call, answer)
    assert type(error).__name__ == kind
    assert isinstance(error, requests.HTTPError) and isinstance(error, TuneInError)
    assert error.response is answer
    assert (error.status, error.retry_after) == (status, seconds)
    survives_pickle_and_copy(error)


@pytest.mark.parametrize("call", CALLS)
def test_retry_after_as_a_date(call):
    when = formatdate(usegmt=True, timeval=__import__("time").time() + 90)
    error = raised(call, reply(503, headers={"Retry-After": when}))
    assert 60 < error.retry_after <= 91


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("status", [403, 404])
def test_an_html_page_is_unavailable(call, status):
    error = raised(call, reply(status, b"<html>", {"Content-Type": "text/html"}))
    assert (type(error).__name__, error.status) == ("Unavailable", status)


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("content", [
    b'{"body": [' + b"1" * 5000 + b"]}",
    b"[" * 100000 + b"]" * 100000,
], ids=["huge-integer", "deep"])
def test_a_reply_over_a_limit_of_python_is_unreadable(call, content):
    error = raised(call, reply(content=content))
    assert type(error).__name__ == "UnreadableReply"
    assert isinstance(error, (ValueError, RecursionError))
    # Python 3.14 reads deep nesting: then no parser error is the cause
    assert error.__cause__ is not None or content.startswith(b"[")


@pytest.mark.parametrize("call", CALLS)
def test_a_reply_that_is_not_json_is_still_a_json_error(call):
    error = raised(call, reply(content=b"<html>", headers={"Content-Type": "text/html"}))
    assert type(error).__name__ == "UnreadableReply"
    assert isinstance(error, requests.JSONDecodeError)
    survives_pickle_and_copy(error)


@pytest.mark.parametrize("url, kind", [
    ("http://[broken", ValueError), ("http:///Tune.ashx?id=s1", requests.exceptions.InvalidURL),
])
def test_a_malformed_url_is_not_unavailable(url, kind):
    with pytest.raises(kind) as info:
        TuneIn.get_stream_urls(url)
    assert not isinstance(info.value, TuneInError)


def test_a_number_is_a_query():
    session = Session()
    assert TuneIn.search(1010, session=session)
    assert session.sent[0][1]["query"] == 1010


@pytest.mark.parametrize("bad", ["x", 3, None, [], {"type": "audio", "item": "station"}],
                         ids=["text", "number", "null", "list", "no-url"])
def test_one_bad_entry_is_skipped_with_a_warning(bad, caplog):
    with caplog.at_level(logging.WARNING):
        found = TuneIn.search("x", session=Session({"body": [bad, station()]}))
    assert [s.artist for s in found] == ["a"] and caplog.records
    with pytest.raises(TuneInError) as info:
        TuneIn.search("x", session=Session({"body": [bad]}))
    assert type(info.value).__name__ == "UnreadableReply"
    assert isinstance(info.value, (AttributeError, KeyError))


@pytest.mark.parametrize("bad", ["x", 3, None, {}], ids=["text", "number", "null", "empty"])
def test_one_bad_stream_is_skipped_with_a_warning(bad, caplog):
    tune = {"body": [bad, STREAM["body"][0]]}
    with caplog.at_level(logging.WARNING):
        assert len(TuneIn.search("x", session=Session(tune=tune))) == 1
    assert caplog.records


@pytest.mark.parametrize("children", [3, "x", [3]])
def test_featured_with_no_readable_station_raises(children):
    with pytest.raises(TuneInError):
        TuneIn.featured(session=Session({"body": [{"children": children}]}))


@pytest.mark.parametrize("describe", [requests.ConnectionError("down"), {"body": [3]}],
                         ids=["down", "bad"])
def test_a_failed_details_request_keeps_the_station_and_warns(describe, caplog):
    session = Session(describe=describe)
    with caplog.at_level(logging.WARNING):
        found = TuneIn.search("x", session=session, enrich=True)
        TuneInStation({"station_id": "s1"}, session=session).enrich()
    assert len(found) == 1 and len(caplog.records) == 2


def test_the_time_limit_is_ten_seconds_unless_the_caller_sets_it():
    for kwargs, seconds in (({}, 10), ({"timeout": 3}, 3)):
        session = Session(describe={"body": [{}]})
        client = TuneIn(session=session, **kwargs)
        client.search_stations("x", enrich=True)
        TuneIn.get_stream_urls(TUNE, session=session, **kwargs)
        station_ = TuneInStation({"station_id": "s1"}, session=session)
        station_.enrich(**kwargs)
        assert set(session.timeouts) == {seconds}


SAVED = json.loads((Path(__file__).parents[2] / "docs/fixtures/responses.json").read_text())
ODD = [None, True, 0, -1, "", "x", [], {}, [None], [[]], {"body": None}, float("inf"), 10 ** 400]


def mutate(value, rng):
    if rng.random() < 0.12:
        return rng.choice(ODD)
    if isinstance(value, dict):
        return {key: mutate(item, rng) for key, item in value.items() if rng.random() > 0.05}
    if isinstance(value, list):
        return [mutate(item, rng) for item in value]
    return value


def test_fuzz_over_the_saved_replies():
    rng = random.Random(20261223)
    saved = {name: next(r["body"] for r in SAVED if name in r["url"])
             for name in ("Search", "Tune", "Describe")}
    for _ in range(1500):
        session = Session(mutate(saved["Search"], rng), mutate(saved["Tune"], rng),
                          mutate(saved["Describe"], rng))
        try:
            for found in TuneIn.search("x", session=session, enrich=True):
                found.station_id, found.title, found.stream
        except TuneInError:
            pass


def test_a_number_that_is_not_finite_does_not_cost_the_search():
    session = Session(found={"body": [station(reliability=float("nan"))]},
                      tune={"body": [{"url": "http://s", "bitrate": float("inf")}]})
    assert [s.bit_rate for s in TuneIn.search("x", session=session)] == [float("inf")]


class OldStreams(TuneIn):
    """A subclass from before ``timeout``."""

    @classmethod
    def get_stream_urls(cls, url, session=None):
        return [{"url": "http://own"}]


class OldListings(TuneIn):
    @classmethod
    def search(cls, query, enrich=False, session=None):
        return ["own search"]

    @classmethod
    def featured(cls, enrich=False, session=None):
        return ["own featured"]

    @classmethod
    def get_stream_urls(cls, url, session=None):
        return ["own streams"]


def test_an_override_of_get_stream_urls_without_a_time_limit_still_works():
    assert [s.stream for s in OldStreams.search("x", session=Session())] == ["http://own"]
    found = OldStreams.featured(session=Session({"body": [{"children": [station()]}]}))
    assert [s.stream for s in found] == ["http://own"]


def test_the_methods_of_a_client_accept_overrides_without_a_time_limit():
    client = OldListings(session=Session())
    assert client.search_stations("x") == ["own search"]
    assert client.featured_stations() == ["own featured"]
    assert client.stream_urls(TUNE) == ["own streams"]


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("status", [0, 200])
def test_a_transport_error_with_a_reply_of_no_error_status(call, status):
    class CurlLike(OSError):
        __module__ = "curl_cffi.requests.exceptions"

    first = CurlLike(18, "cut")
    first.response = reply(status)
    error = raised(call, first)
    assert type(error).__name__ == "Unavailable" and error.status is None
    assert isinstance(error, CurlLike) and str(status) not in str(error)


@pytest.mark.parametrize("call", CALLS)
def test_a_transport_error_keeps_its_errno(call):
    first = ConnectionRefusedError(111, "Connection refused")
    error = raised(call, first)
    assert isinstance(error, ConnectionRefusedError)
    for twin in (error, pickle.loads(pickle.dumps(error)), copy.copy(error)):
        assert (twin.errno, twin.strerror) == (111, "Connection refused")


@pytest.mark.parametrize("call", CALLS)
def test_a_challenge_of_the_session_is_still_that_error(call):
    first = RuntimeError("bot challenge served")
    error = raised(call, first)
    assert type(error).__name__ == "Unavailable"
    assert isinstance(error, RuntimeError) and error.__cause__ is first


def test_a_challenge_at_the_streams_is_not_a_bad_entry():
    with pytest.raises(TuneInError) as info:
        TuneIn.search("x", session=Session(tune=RuntimeError("bot challenge served")))
    assert type(info.value).__name__ == "Unavailable"
    assert "entry" not in str(info.value)


class NoHeaders:
    status_code = 403

    def raise_for_status(self):
        raise requests.HTTPError("403", response=self)


@pytest.mark.parametrize("call", CALLS)
def test_a_reply_without_headers_is_still_an_http_error(call):
    class Bare(Session):
        def _answer(self, answer):
            return answer

    answer = NoHeaders()
    with pytest.raises(requests.HTTPError) as info:
        CALLS[call](Bare(answer, answer))
    assert info.value.status == 403


@pytest.mark.parametrize("call", CALLS)
def test_a_retry_after_that_is_not_a_number(call):
    error = raised(call, reply(429, headers={"Retry-After": "\u00b2"}))
    assert type(error).__name__ == "Unavailable" and error.retry_after is None


def test_a_search_warns_once_about_details(caplog):
    session = Session({"body": [station("a"), station("b"), station("c")]},
                      describe=requests.ConnectionError("down"))
    with caplog.at_level(logging.WARNING):
        assert len(TuneIn.search("x", session=session, enrich=True)) == 3
    assert len(caplog.records) == 1 and "3" in caplog.text


@pytest.mark.parametrize("call", CALLS)
def test_bases_that_python_cannot_join(call):
    class Solid(RuntimeError):
        __slots__ = ("extra",)

    first = Solid("down")
    error = raised(call, first)
    assert type(error).__name__ == "Unavailable" and error.__cause__ is first


@pytest.mark.parametrize("call", CALLS)
def test_an_error_that_is_wrapped_two_times_can_be_pickled(call):
    once = raised(call, requests.ConnectionError("down"))
    twice = raised(call, once)
    assert isinstance(twice, requests.ConnectionError)
    for twin in (pickle.loads(pickle.dumps(twice)), copy.copy(twice), copy.deepcopy(twice)):
        assert type(twin) is type(twice) and str(twin) == str(twice)


@pytest.mark.parametrize("call", CALLS)
def test_too_many_redirects_keeps_the_reply(call):
    answer = reply(302)
    error = raised(call, requests.TooManyRedirects("loop", response=answer))
    assert isinstance(error, requests.TooManyRedirects)
    assert (error.status, error.response) == (302, answer)


@pytest.mark.parametrize("call", CALLS)
def test_an_error_of_a_hook_keeps_the_reply(call):
    answer = reply(503, headers={"Retry-After": "7"})
    error = raised(call, requests.HTTPError("hook", response=answer))
    assert (error.status, error.retry_after, error.response) == (503, 7.0, answer)


def test_a_reply_that_is_not_json_keeps_the_parts_of_the_parser_error():
    error = raised("search", reply(content=b"no json"))
    assert isinstance(error, requests.JSONDecodeError)
    for twin in (error, pickle.loads(pickle.dumps(error)), copy.deepcopy(error)):
        assert (twin.doc, twin.pos) == ("no json", 0) and twin.msg
    assert "no json" not in str(error)


@pytest.mark.parametrize("fails", [requests.ConnectionError("x"), reply(500)])
def test_a_password_in_the_url_is_not_in_the_message(fails):
    with pytest.raises(TuneInError) as info:
        TuneIn.get_stream_urls("http://user:secretpw@host/Tune.ashx", session=Session(tune=fails))
    assert "secretpw" not in str(info.value) and "host" in str(info.value)


@pytest.mark.parametrize("name", ["InvalidURL", "InvalidHeader"])
def test_a_wrong_url_or_header_of_curl_cffi_is_left_as_it_is(name):
    wrong = type(name, (OSError, ValueError), {"__module__": "curl_cffi.requests.exceptions"})("bad")
    with pytest.raises(ValueError) as info:
        TuneIn.search("x", session=Session(wrong))
    assert info.value is wrong


def test_a_number_is_still_a_query():
    session = Session()
    assert TuneIn.search(95.8, session=session)
    assert session.sent[0][1]["query"] == 95.8


def test_a_station_with_a_wrong_url_is_an_unreadable_reply():
    session = Session({"body": [station(URL="http://[broken")]})
    with pytest.raises(TuneInError) as info:
        TuneIn.search("x", session=session)
    assert type(info.value).__name__ == "UnreadableReply"
    assert isinstance(info.value, ValueError)


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("first", [requests.RequestException("down"), OSError("down"),
                                   OSError(5, "down")])
def test_the_text_of_an_error_is_the_message(call, first):
    error = raised(call, first)
    assert str(error).endswith(f": {type(first).__name__}")


@pytest.mark.parametrize("call", CALLS)
def test_a_plain_os_error_keeps_its_errno_in_a_copy(call):
    error = raised(call, OSError(5, "Input/output error"))
    for twin in (error, pickle.loads(pickle.dumps(error)), copy.copy(error), copy.deepcopy(error)):
        assert type(twin) is type(error) and str(twin) == str(error)
        assert (twin.errno, twin.strerror) == (5, "Input/output error")
