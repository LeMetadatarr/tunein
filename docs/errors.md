# Errors
<!-- agent-hint
covers: the error classes, what each release raised, and which except catches each
source: tunein/errors.py
generated: no
verify: python -m pytest test/unittests/test_contract.py
see: api.md, dataset.md
-->

A failed call raises one of these classes. All of them are subclasses of `TuneInError`, which is a `RuntimeError`. You can import them from `tunein` or from `tunein.errors`.

| Class | When | Attributes |
| :--- | :--- | :--- |
| `Unavailable` | No usable answer: time limit, connection, a block page, or an HTTP error status | `status` (HTTP status or `None`), `retry_after` (seconds or `None`), `response` |
| `AccessDenied` | 401 or 403 that is not a web page. A subclass of `Unavailable` | as `Unavailable` |
| `UnreadableReply` | The reply is not JSON, has another layout, or holds no station that can be read. It is also a `ValueError` | `response`, for a reply that cannot be parsed |
| `NotFound` | No call raises it. A search without a match gives `[]` | |

Each error is also of the class of the error that caused it. So `except requests.ConnectionError`, `except requests.HTTPError`, `except requests.JSONDecodeError` and `except ValueError` catch what they describe. The first error is the `__cause__`. The message names the call. A user name and password in a URL are not in the message. The `__cause__` of a request error can hold the full URL.

`retry_after` comes from the `Retry-After` header of a 429 or a 503. The client does not wait and does not try again.

A wrong URL given to `get_stream_urls` raises a `ValueError` that is not a `TuneInError`. `None` or `bytes` as the URL raise `TypeError`.

```python
from tunein import TuneIn, TuneInError, Unavailable

try:
    stations = TuneIn.search("demo radio", timeout=5)
except Unavailable as exc:
    print("no answer:", exc.status, exc.retry_after)
except TuneInError as exc:
    print("failed:", exc)
else:
    print(len(stations))
```

```text
1
```

## By version

| Case | 0.1.3a1 and earlier | 0.1.4a1 to 0.1.6a1 | Later releases |
| :--- | :--- | :--- | :--- |
| The list request has no reply | `requests` error | `requests` error | `Unavailable`, also that error |
| The list request has an HTTP error status | `requests.HTTPError` | `requests.HTTPError` | `Unavailable` or `AccessDenied`, also `requests.HTTPError` |
| The list reply is not JSON | `requests.JSONDecodeError` | `requests.JSONDecodeError` | `UnreadableReply`, or `Unavailable` for a block page; also `requests.JSONDecodeError` |
| The list reply holds no result list | `[]` for some layouts, an error of Python for others | `TuneInError` | `UnreadableReply` |
| The stream requests have an error status for all stations | `[]` | the `requests` error of the first | `Unavailable` or `AccessDenied`, also that error |
| A station entry has no `URL` or is not an object | `KeyError` or `AttributeError` | `KeyError` if all fail so, else left out; `AttributeError` for a non-object | left out with a warning; `UnreadableReply`, also that error, if none is left |
| A details request fails | no details | no details | no details, and a warning |

`get_stream_urls` alone, with an HTTP error status on both schemes: `[]` up to 0.1.3a1, then an error.

---
[Home](../README.md) · [Index](index.md)
