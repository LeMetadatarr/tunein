# Station data
<!-- agent-hint
covers: enrich, to_release, external ids and writing JSON lines
source: tunein/__init__.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: api.md
-->

## Details

`enrich=True` on a search, or `station.enrich()` on one station, reads `Describe.ashx` and adds what TuneIn has to `station.raw`: for example `genre_name`, `language`, `location`, `call_sign`, `slogan`, `frequency`, `band`, `twitter_id`, `is_music`, `has_schedule`, `content_classification` and `tunein_url`. A value that the station already has stays. A failed details request raises nothing and logs a warning.

```python
from tunein import TuneIn

station = TuneIn.search("demo radio")[0]
station.enrich()
print(station.raw["genre_name"], "|", station.raw["location"])
```

```text
Jazz | London, UK
```

## mediavocab

`station.to_release()` gives a `Release` with the stream mode continuous, for a `Work` of the type radio. `uri` is the stream, `codec` the media type and `bitrate` the bit rate. `audio_channels` is `stereo` unless `raw` says otherwise.

| Work field | From |
| :--- | :--- |
| `title` | `station.title` |
| `aka` | `call_sign` and `name`, when they differ from the title |
| `content_genres` | `genre_name`, mapped to a mediavocab genre when known |
| `programme_format` | `genre_name` when it names news, talk or sports. The genre list is then empty. |
| `language` | `language`, as a two-letter code when the name is known |
| `country` | `country`, else the end of `location` |

`external_ids` holds `tunein_station_id`, `tunein_url` (the stream list URL), `tunein_logo_url` and, with details, `tunein_web_url`. There is no schedule: the current track has no start or end time, and stays in `work.extra["current_track"]`. When TuneIn has them, `work.extra` also holds `description`, `location`, `slogan`, `frequency`, `band`, `twitter_id` and `content_classification`.

```python
from tunein import TuneIn

release = TuneIn.search("demo radio", enrich=True)[0].to_release()
work = release.work
print(work.title, work.country, work.language, work.content_genres, work.aka)
print(release.uri, release.codec, release.bitrate)
```

```text
Demo Radio GB en ['jazz'] ['DEMO']
https://example.org/s1.aac aac 128
```

## JSON lines

`station.dict` does not hold the details. To keep them, write `station.raw`, which also holds `url`, `genre_id`, `formats` and `reliability`.

```python
import json
from tunein import TuneIn

with open("stations.jsonl", "w", encoding="utf-8") as file:
    for station in TuneIn.search("demo radio", enrich=True):
        file.write(json.dumps(station.raw, ensure_ascii=False) + "\n")

row = json.loads(open("stations.jsonl", encoding="utf-8").readline())
print(row["title"], row["stream"], row["genre_name"])
```

```text
Demo Radio https://example.org/s1.aac Jazz
```

---
[← Prev](api.md) · [Home](index.md)
