"""The country of a station, in the slot of its media type."""
import pytest
from mediavocab import Work
from mediavocab.text.compare import work_hash

from tunein import TuneInStation


@pytest.mark.parametrize("kind", ["", "tv"], ids=["radio", "tv"])
@pytest.mark.parametrize("raw, country", [
    ({"country": "DE"}, "DE"),
    ({"location": "Austin, TX"}, "US"),
    ({"location": "K\u00f6ln, Germany"}, "DE"),
    ({"location": "Seattle-Tacoma, us"}, "US"),
    ({"country": "United Kingdom"}, "United Kingdom"),
    ({"location": "Nowhere"}, ""),
    ({}, ""),
])
def test_the_station_work_has_the_country_of_the_broadcaster(raw, country, kind):
    work = TuneInStation({"title": "S", "guide_id": "s1", "media_type_kind": kind, **raw}).to_release().work
    slots = {"production_country", "publication_country", "broadcaster_country"}
    expected = Work(**work.model_dump(exclude=slots | {"country"}), country=country)

    assert work == expected
    assert work.model_dump() == expected.model_dump()
    assert work_hash(work) == work_hash(expected)
