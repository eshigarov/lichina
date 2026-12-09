"""Key rotation: old ciphertext keeps decrypting, new data uses the new key."""

from __future__ import annotations

import pytest

from lichina.crypto import KeyRing, generate_key, load_master_key


def test_old_ciphertext_survives_rotation() -> None:
    old = load_master_key(generate_key())
    new = load_master_key(generate_key())

    blob = KeyRing([old]).encrypt("Иванов Иван", "d1")

    rotated = KeyRing([new, old])
    assert rotated.decrypt(blob, "d1") == "Иванов Иван"

    fresh = rotated.encrypt("Петров Пётр", "d1")
    assert KeyRing([new]).decrypt(fresh, "d1") == "Петров Пётр"


def test_old_key_alone_cannot_read_new_data() -> None:
    old = load_master_key(generate_key())
    new = load_master_key(generate_key())
    blob = KeyRing([new]).encrypt("секрет", "d1")
    with pytest.raises(ValueError):
        KeyRing([old]).decrypt(blob, "d1")


def test_dossier_binding_still_holds_after_rotation() -> None:
    key = load_master_key(generate_key())
    blob = KeyRing([key]).encrypt("Иванов", "d1")
    with pytest.raises(ValueError):
        KeyRing([key]).decrypt(blob, "d2")
