# tunein
<!-- agent-hint
covers: what tunein is, how to install it and one first run
source: tunein/__init__.py, tunein/cli.py, pyproject.toml
generated: no
verify: python ../.github/scripts/check_examples.py
see: docs/index.md
-->

tunein is an unofficial Python client and command for the TuneIn radio directory at `opml.radiotime.com`. It searches for stations, gives their stream URLs, reads station details and converts a station to a [mediavocab](https://github.com/TigreGotico/mediavocab) `Release`. It needs no API key.

It does not play or record audio. It does not read podcasts or browse categories.

You are responsible for the terms of [TuneIn](https://tunein.com/policies/).

## Install

You need Python 3.11 or later. Give `--prerelease=allow`, because a plain install picks an old release.

```bash
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow "tunein>=0.1.3a1"
```

To install from a clone instead:

```bash
git clone https://github.com/LeMetadatarr/tunein
cd tunein
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow .
```

## Quickstart

```bash
tunein search "Radio Paradise"
tunein search "Radio Paradise" --format json
```

```python
from tunein import TuneIn

for station in TuneIn.search("demo radio"):
    print(station.title, station.stream, station.bit_rate, station.media_type)
```

```text
Demo Radio https://example.org/s1.aac 128 aac
```

A search makes one request for the list and one more for each station in it. A broad query can find many stations, so it can take long.

## Documentation

| Page | What you get there |
| :--- | :--- |
| [Documentation index](docs/index.md) | The reading order |
| [Search and stations](docs/api.md) | Calls, fields, the command, errors and sessions |
| [Station data](docs/dataset.md) | Station details, `to_release` and JSON lines |

## License

Apache-2.0
