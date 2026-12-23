# Search and stations
<!-- agent-hint
covers: TuneIn calls, TuneInStation fields, the tunein command, errors, sessions
source: tunein/__init__.py, tunein/transport.py, tunein/subcommands/search.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: dataset.md
-->

## Calls

| Call | Result |
| :--- | :--- |
| `TuneIn.search(query, enrich=False, session=None)` | A list of `TuneInStation` |
| `TuneIn.featured(enrich=False, session=None)` | The local stations that TuneIn picks for your IP address |
| `TuneIn.get_stream_urls(url, session=None)` | The stream entries of a `Tune.ashx` URL, as dicts |

The same three are methods of a client object: `search_stations(query, enrich=False)`, `featured_stations(enrich=False)` and `stream_urls(url)`.

The result holds one `TuneInStation` for each stream. A station with four streams is four items. Entries that are not stations, or that are marked unavailable, are left out.

`search` and `featured` make one request for the list, then one for each station. With `enrich=True` they make one more for each station.

```python
from tunein import TuneIn

for station in TuneIn.featured():
    print(station.title, "|", station.artist)
```

```text
A made-up show | Local Demo
```

## Station fields

| Field | Value |
| :--- | :--- |
| `title` | The current track or show when TuneIn sends one, else the station name |
| `artist` | The station name |
| `description` | The subtitle of the entry, or `""` |
| `image` | Logo URL |
| `stream` | Stream URL. It can be a playlist, and it can hold a token that expires. |
| `bit_rate` | kbit/s |
| `media_type` | For example `mp3`, `aac` or `hls` |
| `station_id` | For example `s25419` |
| `raw` | All fields of the entry |

`station.match(phrase)` gives the likeness of the phrase and `title`, from 0 to 100. Without a phrase it uses the search query. `station.dict` gives `artist`, `bit_rate`, `description`, `image`, `match`, `media_type`, `stream` and `title`.

## Command

`tunein search <station>` prints a table. The titles are terminal links to the streams. `--format json` prints the `dict` of each station. The command sorts by `match`, then by bit rate. It exits with status 1 when there is no result.

## Errors

| Case | Result |
| :--- | :--- |
| The list request fails with an HTTP error status | `requests.HTTPError` |
| The list reply reports an error or holds no result list | `tunein.TuneInError` |
| The list reply is not JSON | `requests.exceptions.JSONDecodeError` |
| No station matches | `[]` |
| A connection error on the list request | A `requests` exception |
| The stream request fails for some stations | Those stations are left out, and a warning is logged |
| The stream requests fail for all stations | The exception of the first one |
| A details request fails | The station has no details |

Every request has a timeout of 10 seconds.

## Sessions and proxies

Give a `requests.Session` to set headers or proxies. Without one, the class calls use the `requests` module, which honours `HTTP_PROXY` and `HTTPS_PROXY`.

```python
import requests
from tunein import TuneIn

session = requests.Session()
session.headers["User-Agent"] = "my-app/1.0"
client = TuneIn(session=session)
print(client.search_stations("demo radio"))
```

```text
[Demo Radio]
```

The extra `stealth` installs `curl_cffi`. With `TUNEIN_TRANSPORT=curl_cffi`, each call without a session uses a `curl_cffi` session that imitates Chrome, and so does the command. The exceptions of that session are `curl_cffi.requests.exceptions` classes, not `requests` classes.

---
[← Prev](index.md) · [Home](index.md) · [Next →](dataset.md)
