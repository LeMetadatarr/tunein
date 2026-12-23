"""The errors of this package.

Each error is also the error that a caller caught before for that failure:
the error of ``requests`` or of the parser.
"""
from __future__ import annotations

import time
from email.utils import parsedate_to_datetime
from functools import lru_cache

import requests


class TuneInError(RuntimeError):
    """Base class of every error that this package raises."""


class NotFound(TuneInError, requests.HTTPError):
    """TuneIn answered that the item does not exist.

    No call raises it: a search without a match gives an empty list.
    """


class Unavailable(TuneInError, requests.RequestException):
    """No usable answer: time limit, connection, 429, 5xx or a block page."""

    status: int | None = None
    retry_after: float | None = None

    def __reduce__(self):  # for a cause that gives no joined class
        return _restore, (type(self), type(self), self.args), _state(self)

    def __str__(self) -> str:  # not the "[Errno ...]" form of OSError
        return str(self.args[0]) if self.args else ""


class AccessDenied(Unavailable):
    """HTTP 401 or 403 without a block page."""


class UnreadableReply(TuneInError, ValueError):
    """The reply is not what the call expects."""


def _state(exc: BaseException) -> dict:
    """What a copy of *exc* takes over."""
    state = dict(exc.__dict__)
    if isinstance(exc, OSError):  # these are not in the __dict__
        state.update(errno=exc.errno, strerror=exc.strerror, filename=exc.filename)
    return state


def _restore(kind: type, error: type, args: tuple) -> BaseException:
    """An unpickled or copied error of the class that :func:`_also` makes."""
    return _blank(_also(kind, error), args)


def _blank(cls: type, args: tuple) -> BaseException:
    """An instance with *args*, and no ``__init__``: that of the parser class
    asks for more than a message."""
    # CPython refuses RuntimeError.__new__ for a class that is an OSError too
    exc = OSError.__new__(cls) if issubclass(cls, OSError) else cls.__new__(cls)
    exc.args = args
    return exc


def _also(kind: type, error: type) -> type:
    """:func:`_join`, for an *error* that this module joined before too."""
    # join its other class, not the joined one, so that the error still pickles
    return _join(kind, vars(error).get("_joined", error))


@lru_cache(maxsize=None)
def _join(kind: type, error: type) -> type:
    """*kind* as a subclass of *error* too, so ``except error`` catches it, or
    *kind* alone when Python cannot join the two."""
    if issubclass(kind, error):
        return kind

    def reduce(self):
        return _restore, (kind, error, self.args), _state(self)

    # __str__: KeyError and UnicodeError do not print a plain message
    try:
        return type(kind.__name__, (kind, error), {
            "__module__": __name__, "__reduce__": reduce, "_joined": error,
            "__str__": lambda self: str(self.args[0])})
    except TypeError:
        return kind


def raised(kind: type, error: BaseException, message: str, **state) -> BaseException:
    """A *kind* with *message* that is also of the class of *error*."""
    exc = _blank(_also(kind, type(error)), (message,))
    exc.__dict__.update({"response": None, "request": None},
                        **getattr(error, "__dict__", {}))
    exc.__dict__.update(state)
    if isinstance(error, OSError):
        exc.errno, exc.strerror, exc.filename = error.errno, error.strerror, error.filename
    return exc


def _is_transport(error: BaseException) -> bool:
    """A failure to get a reply. A wrong URL or argument is not one."""
    if isinstance(error, ValueError):
        return False
    # RuntimeError: a session such as that of unblock_requests raises it for a
    # challenge. curl_cffi is optional, and its errors are not those of requests
    return (isinstance(error, (OSError, RuntimeError))
            or type(error).__module__.startswith("curl_cffi"))


def _retry_after(response) -> float | None:
    """The seconds that ``Retry-After`` asks for, given as a number or a date."""
    header = str(getattr(response, "headers", {}).get("Retry-After") or "").strip()
    if header.isdecimal():
        return float(header)
    try:
        return max(0.0, parsedate_to_datetime(header).timestamp() - time.time())
    except (ValueError, TypeError, OverflowError):
        return None


def ask(what: str, send, url: str, **kwargs):
    """The reply of ``send(url)``, when its HTTP status is a success."""
    try:
        response = send(url, **kwargs)
        response.raise_for_status()
    except Exception as exc:
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
        # curl_cffi gives a reply of status 0 or 200 with a transport error
        if status is None or status < 400:
            if not _is_transport(exc):
                raise
            # a redirect status says why, 0 and 200 of curl_cffi say nothing
            raise raised(Unavailable, exc, f"{what}: {type(exc).__name__}",
                         status=status if status and status >= 300 else None) from exc
        html = ("html" in getattr(response, "headers", {}).get("Content-Type", "")
                or _is_block_page(response))
        kind = AccessDenied if status in (401, 403) and not html else Unavailable
        raise raised(kind, exc, f"{what}: HTTP {status}", status=status,
                     response=response,
                     retry_after=_retry_after(response) if status in (429, 503) else None
                     ) from exc
    return response


def _is_block_page(response) -> bool:
    if getattr(response, "headers", {}).get("cf-mitigated"):
        return True
    text = getattr(response, "text", "")
    return "challenge-form" in text or "<title>Just a moment" in text


def json_of(what: str, response):
    """The JSON of *response*."""
    try:
        data = response.json()
    except (ValueError, OverflowError, RecursionError) as exc:
        if _is_block_page(response):
            raise raised(Unavailable, exc, f"{what}: a block page",
                         status=response.status_code, response=response) from exc
        raise raised(UnreadableReply, exc, f"{what}: the reply is not JSON",
                     response=response) from exc
    return data
