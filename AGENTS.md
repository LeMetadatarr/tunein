# AGENTS.md

tunein is a client and command for the TuneIn radio directory.

| Path | Content |
| :--- | :--- |
| `tunein/__init__.py` | requests, stations, details and mediavocab conversion |
| `tunein/transport.py` | the default session |
| `tunein/subcommands/search.py` | the `tunein search` command |
| `docs/` | user documentation and made-up response fixtures |

## Commands

```bash
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow -e ".[test]"
pytest test/ -q
git clone https://github.com/LeMetadatarr/.github ../.github  # once
python ../.github/scripts/check_examples.py
```

The checker runs the Python examples of the README and the docs against `docs/fixtures/responses.json`, without network.

## Rules

- Do not edit `version.py`.
- A search makes one request for each station. Use a made-up fixture in tests.
- When you change a station field, change `docs/`.
