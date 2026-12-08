from __future__ import annotations

from lichina.detectors import build_pipeline
from lichina.detectors.checksums import inn10 as ok_inn10
from lichina.detectors.checksums import luhn, ogrn, snils

from .helpers import card, inn10, inn12
from .helpers import snils as snils_str


def kinds(text: str) -> list[str]:
    return [f.kind for f in build_pipeline().run(text)]


def test_inn10_checksum():
    assert ok_inn10(inn10())
    assert not ok_inn10("7707083894")


def test_card_luhn():
    assert luhn(card())
    assert not luhn("4276123456789012")


def test_snils_checksum():
    assert snils(snils_str())
    assert not snils("112-233-445 96")


def test_ogrn_checksum():
    assert ogrn("1027700132195")
    assert not ogrn("1027700132196")


def test_detects_card_with_spaces():
    assert "CRD" in kinds(f"карта {card()[:4]} {card()[4:8]} {card()[8:12]} {card()[12:]}")


def test_detects_labelled_inn():
    assert "INN" in kinds(f"ИНН {inn12()}")


def test_ignores_plain_ten_digits_without_label():
    assert "INN" not in kinds("заказ 1234567890 отправлен")


def test_detects_person_with_patronymic():
    assert "PER" in kinds("Петров Иван Сергеевич подписал договор")


def test_does_not_detect_two_words():
    assert "PER" not in kinds("Иван Петров пришёл")


def test_detects_address():
    assert "ADR" in kinds("г. Москва, ул. Лесная, д. 1, кв. 13")


def test_detects_phone_email():
    assert kinds("звоните +7 (495) 565-32-72 или пишите a.b@mail.ru") == ["TEL", "EML"]
