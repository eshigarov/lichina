"""Generate a synthetic, deterministic RU PII corpus.

All values are fabricated; identifiers are checksum-valid so detectors are tested
honestly, not on garbage. Run: python scripts/gen_corpus.py
"""

from __future__ import annotations

import random
from pathlib import Path

import yaml

random.seed(20261208)

FIRST_M = [
    "Иван",
    "Пётр",
    "Сергей",
    "Алексей",
    "Дмитрий",
    "Андрей",
    "Михаил",
    "Николай",
    "Олег",
    "Тимур",
]
FIRST_F = [
    "Анна",
    "Мария",
    "Елена",
    "Ольга",
    "Ирина",
    "Наталья",
    "Татьяна",
    "Светлана",
    "Юлия",
    "Вера",
]
MID = [
    "Иванович",
    "Петрович",
    "Сергеевич",
    "Алексеевич",
    "Дмитриевич",
    "Андреевич",
    "Ивановна",
    "Петровна",
    "Сергеевна",
    "Алексеевна",
    "Дмитриевна",
    "Андреевна",
]
LAST_M = [
    "Петров",
    "Смирнов",
    "Кузнецов",
    "Попов",
    "Волков",
    "Морозов",
    "Новиков",
    "Фёдоров",
    "Соколов",
    "Лебедев",
]
LAST_F = [
    "Петрова",
    "Смирнова",
    "Кузнецова",
    "Попова",
    "Волкова",
    "Морозова",
    "Новикова",
    "Фёдорова",
    "Соколова",
    "Лебедева",
]
CITIES = [
    "Москва",
    "Казань",
    "Самара",
    "Пермь",
    "Тюмень",
    "Омск",
    "Уфа",
    "Воронеж",
    "Саратов",
    "Ижевск",
]
STREETS = [
    "Лесная",
    "Садовая",
    "Центральная",
    "Школьная",
    "Парковая",
    "Мира",
    "Зелёная",
    "Трудовая",
]
ORGS = ["ООО «Ромашка»", "АО «Вектор»", "ПАО «Север»", "ООО «Гранит»", "АО «Полюс»"]


def inn10() -> str:
    base = "".join(random.choice("0123456789") for _ in range(9))
    w = (2, 4, 10, 3, 5, 9, 4, 6, 8)
    c = sum(int(d) * x for d, x in zip(base, w, strict=False)) % 11 % 10
    return base + str(c)


def inn12() -> str:
    b = "".join(random.choice("0123456789") for _ in range(10))
    w1 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    c1 = sum(int(d) * x for d, x in zip(b, w1, strict=False)) % 11 % 10
    b2 = b + str(c1)
    w2 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    c2 = sum(int(d) * x for d, x in zip(b2, w2, strict=False)) % 11 % 10
    return b2 + str(c2)


def snils() -> str:
    while True:
        base = "".join(random.choice("0123456789") for _ in range(9))
        total = sum(int(d) * (9 - i) for i, d in enumerate(base))
        if total > 101:
            total %= 101
        if total in (100, 101):
            total = 0
        if total < 100:
            return f"{base[:3]}-{base[3:6]}-{base[6:9]} {total:02d}"


def ogrn() -> str:
    b = "1" + "".join(random.choice("0123456789") for _ in range(11))
    return b + str(int(b) % 11 % 10)


def card() -> str:
    prefix = random.choice(["4276", "5536", "2202", "4111"])
    body = prefix + "".join(random.choice("0123456789") for _ in range(11))
    total = 0
    for i, ch in enumerate(reversed(body)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return body + str((10 - total % 10) % 10)


def phone() -> str:
    a, b = random.randint(100, 999), random.randint(10, 99)
    return f"+7 ({random.randint(900, 999)}) {a}-{b}-{random.randint(10, 99)}"


def person(gender: str | None = None) -> tuple[str, str, str]:
    g = gender or random.choice(["m", "f"])
    if g == "m":
        return random.choice(FIRST_M), random.choice(MID[:6]), random.choice(LAST_M)
    return random.choice(FIRST_F), random.choice(MID[6:]), random.choice(LAST_F)


def address() -> str:
    return (
        f"г. {random.choice(CITIES)}, ул. {random.choice(STREETS)}, "
        f"д. {random.randint(1, 90)}, кв. {random.randint(1, 200)}"
    )


def build(n_per_kind: int = 26) -> list[dict]:
    out: list[dict] = []

    for _ in range(n_per_kind):
        f, m, last = person("m")
        ph, em = phone(), f"user{random.randint(1, 999)}@mail.ru"
        out.append(
            {
                "text": f"Клиент {last} {f} {m}, тел. {ph}, email: {em}",
                "entities": [
                    {"value": f"{last} {f} {m}", "kind": "PER"},
                    {"value": ph, "kind": "TEL"},
                    {"value": em, "kind": "EML"},
                ],
            }
        )
    for _ in range(n_per_kind):
        f, m, last = person("f")
        adr = address()
        out.append(
            {
                "text": f"{last} {f} {m} проживает по адресу {adr}",
                "entities": [
                    {"value": f"{last} {f} {m}", "kind": "PER"},
                    {"value": adr, "kind": "ADR"},
                ],
            }
        )
    for _ in range(n_per_kind):
        v = inn10()
        out.append({"text": f"ИНН организации: {v}", "entities": [{"value": v, "kind": "INN"}]})
    for _ in range(n_per_kind):
        v = inn12()
        out.append(
            {
                "text": f"ИНН сотрудника {v}, просим проверить",
                "entities": [{"value": v, "kind": "INN"}],
            }
        )
    for _ in range(n_per_kind):
        v = snils()
        out.append(
            {"text": f"СНИЛС застрахованного лица: {v}", "entities": [{"value": v, "kind": "SNL"}]}
        )
    for _ in range(n_per_kind):
        v = ogrn()
        out.append(
            {"text": f"ОГРН компании {v} подтверждён", "entities": [{"value": v, "kind": "OGR"}]}
        )
    for _ in range(n_per_kind):
        v = card()
        out.append(
            {"text": f"Оплата картой {v} прошла успешно", "entities": [{"value": v, "kind": "CRD"}]}
        )
    for _ in range(n_per_kind):
        v = f"{random.randint(10, 99)} {random.randint(10, 99)} № {random.randint(100000, 999999)}"
        out.append({"text": f"Паспорт {v} выдан ОУФМС", "entities": [{"value": v, "kind": "PSP"}]})

    # Hard cases: no fixed shape, rules alone cannot see them.
    for _ in range(n_per_kind // 2):
        f, m, last = person("m")
        out.append(
            {
                "text": f"Вчера звонил {last} по поводу заявки",
                "hard": True,
                "entities": [{"value": last, "kind": "PER"}],
            }
        )
    for _ in range(n_per_kind // 2):
        f, m, last = person("f")
        out.append(
            {
                "text": f"Менеджер {f} {last} подготовил отчёт",
                "hard": True,
                "entities": [{"value": f"{f} {last}", "kind": "PER"}],
            }
        )
    for _ in range(n_per_kind // 2):
        org = random.choice(ORGS)
        out.append(
            {
                "text": f"Договор с {org} продлён",
                "hard": True,
                "entities": [{"value": org, "kind": "ORG"}],
            }
        )
    # Negative controls: look like addresses or names, are not.
    for _ in range(6):
        out.append(
            {
                "text": "Передайте посылку лично в офисе, подъезд закрыт",
                "hard": True,
                "entities": [],
            }
        )
    out.append({"text": "Иван-чай растёт у реки", "hard": True, "entities": []})
    return out


def main() -> None:
    items = build()
    path = Path(__file__).resolve().parent.parent / "tests" / "corpus" / "ru_pii.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(
            {"version": 1, "count": len(items), "items": items}, allow_unicode=True, sort_keys=False
        ),
        encoding="utf-8",
    )
    print(f"wrote {len(items)} cases to {path}")


if __name__ == "__main__":
    main()
