"""Tests for the optional Natasha adapter.

Skipped automatically when the `ner` extra is not installed, so the default
test run stays dependency-light.
"""

from __future__ import annotations

import pytest

pytest.importorskip("natasha")

from lichina.detectors import build_pipeline  # noqa: E402
from lichina.detectors.ner import NerDetector  # noqa: E402


@pytest.fixture(scope="module")
def ner() -> NerDetector:
    return NerDetector()


def kinds(detector: NerDetector, text: str) -> list[tuple[str, str]]:
    return [(f.kind, f.value) for f in detector.detect(text)]


def test_two_word_person(ner: NerDetector) -> None:
    assert ("PER", "Иван Петров") in kinds(ner, "Менеджер Иван Петров подготовил отчёт")


def test_bare_surname(ner: NerDetector) -> None:
    assert ("PER", "Смирнов") in kinds(ner, "Вчера звонил Смирнов по поводу заявки")


def test_org_with_legal_form(ner: NerDetector) -> None:
    assert ("ORG", "ООО «Ромашка»") in kinds(ner, "Договор с ООО «Ромашка» продлён")


def test_rejects_address_words(ner: NerDetector) -> None:
    assert not [k for k in kinds(ner, "Улица Садовая, дом 5") if k[0] == "ORG"]


def test_rejects_hyphenated_common_noun(ner: NerDetector) -> None:
    assert not [k for k in kinds(ner, "Иван-чай растёт у реки") if k[0] == "PER"]


def test_rejects_bare_abbreviation_as_org(ner: NerDetector) -> None:
    assert not [k for k in kinds(ner, "Паспорт выдан ОУФМС") if k[0] == "ORG"]


def test_pipeline_keeps_full_name_from_rules() -> None:
    found = [
        (f.kind, f.value)
        for f in build_pipeline(enable_ner=True).run("Клиент Петров Иван Сергеевич подписал")
    ]
    assert ("PER", "Петров Иван Сергеевич") in found
    assert sum(1 for k, _ in found if k == "PER") == 1
