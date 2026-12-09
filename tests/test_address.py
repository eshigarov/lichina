"""Address chain detector: formats, boundaries and false-positive guards."""

from __future__ import annotations

import pytest

from lichina.detectors.address import AddressDetector

d = AddressDetector()


def values(text: str) -> list[str]:
    return [f.value for f in d.detect(text)]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("г. Москва, ул. Лесная, д. 1, кв. 13", "г. Москва, ул. Лесная, д. 1, кв. 13"),
        ("наб. Советская 82 кв. 245", "наб. Советская 82 кв. 245"),
        ("пр. 9 Января 10", "пр. 9 Января 10"),
        ("ул. 8 Марта 52 кв. 18 подъезд 4", "ул. 8 Марта 52 кв. 18 подъезд 4"),
        (
            "г. Смоленск, пр. 40 лет Октября, д. 110, кв. 81",
            "г. Смоленск, пр. 40 лет Октября, д. 110, кв. 81",
        ),
        ("наб.Лесозаводская, д. 173, кв. 222", "наб.Лесозаводская, д. 173, кв. 222"),
        ("Бологое, пер. Городская 149", "Бологое, пер. Городская 149"),
        ("наб. абрикосовая 66 кв. 5", "наб. абрикосовая 66 кв. 5"),
    ],
)
def test_detects_forms(text: str, expected: str) -> None:
    assert values(text) == [expected]


@pytest.mark.parametrize(
    "text",
    [
        "2024 г. заключён договор",
        "передать Милен Лихачев",
        "первый подъезд закрыт",
        "передайте посылку лично",
        "Договор с ООО «Ромашка» подписан",
        "ул. Попова",  # street only, no house: not an address
    ],
)
def test_no_false_positives(text: str) -> None:
    assert values(text) == []


def test_two_addresses_split_by_conjunction() -> None:
    text = "ш. Коллективная 26 кв. 9 и пер. Звездная 179 кв. 80"
    assert len(values(text)) == 2


def test_region_prefix_is_not_glued() -> None:
    text = "Хабаровский край, Саратов, пер. Хуторская 134"
    found = values(text)
    assert len(found) == 1
    assert found[0].endswith("пер. Хуторская 134")
