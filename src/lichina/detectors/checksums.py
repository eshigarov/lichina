"""Checksum validators for Russian identifiers."""

from __future__ import annotations


def digits_only(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


def luhn(number: str) -> bool:
    ds = digits_only(number)
    if not 13 <= len(ds) <= 19:
        return False
    total = 0
    for i, ch in enumerate(reversed(ds)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def inn10(number: str) -> bool:
    ds = digits_only(number)
    if len(ds) != 10:
        return False
    weights = (2, 4, 10, 3, 5, 9, 4, 6, 8)
    control = sum(int(d) * w for d, w in zip(ds, weights, strict=False)) % 11 % 10
    return control == int(ds[9])


def inn12(number: str) -> bool:
    ds = digits_only(number)
    if len(ds) != 12:
        return False
    w1 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    w2 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    c1 = sum(int(d) * w for d, w in zip(ds[:10], w1, strict=False)) % 11 % 10
    c2 = sum(int(d) * w for d, w in zip(ds[:11], w2, strict=False)) % 11 % 10
    return c1 == int(ds[10]) and c2 == int(ds[11])


def snils(number: str) -> bool:
    ds = digits_only(number)
    if len(ds) != 11:
        return False
    base, control = ds[:9], int(ds[9:])
    total = sum(int(d) * (9 - i) for i, d in enumerate(base))
    if total > 101:
        total %= 101
    if total in (100, 101):
        total = 0
    return total == control


def ogrn(number: str) -> bool:
    ds = digits_only(number)
    if len(ds) == 13:
        return int(ds[:12]) % 11 % 10 == int(ds[12])
    if len(ds) == 15:
        return int(ds[:14]) % 13 % 10 == int(ds[14])
    return False
