"""Heuristic person-name detection for Russian text.

Only matches forms containing a patronymic (-ович/-евич/-ична/-овна/-евна),
which keeps false positives low. Bare "Имя Фамилия" is intentionally not matched.
"""

from __future__ import annotations

import re

from .base import Finding

_PATRONYMIC = r"(?:[А-ЯЁ][а-яё]+(?:ович|евич|ьич|овна|евна|ична|инична))"
_NAME = r"[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?"
_SURNAME = r"[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?"

_PATTERNS = [
    # Фамилия Имя Отчество
    re.compile(rf"(?<![А-Яа-яЁё])({_SURNAME})\s+({_NAME})\s+({_PATRONYMIC})(?![А-Яа-яЁё])"),
    # Имя Отчество Фамилия
    re.compile(rf"(?<![А-Яа-яЁё])({_NAME})\s+({_PATRONYMIC})\s+({_SURNAME})(?![А-Яа-яЁё])"),
    # Имя Отчество
    re.compile(rf"(?<![А-Яа-яЁё])({_NAME})\s+({_PATRONYMIC})(?![А-Яа-яЁё])"),
    # Фамилия И.О. / И.О. Фамилия
    re.compile(rf"(?<![А-Яа-яЁё])({_SURNAME})\s+([А-ЯЁ])\.\s?([А-ЯЁ])\.(?![А-Яа-яЁё])"),
    re.compile(rf"(?<![А-Яа-яЁё])([А-ЯЁ])\.\s?([А-ЯЁ])\.\s?({_SURNAME})(?![А-Яа-яЁё])"),
]

# Words that look like patronymics but are not.
_STOP = {"Отечество", "Отчество"}


class NameDetector:
    name = "names-ru"

    def detect(self, text: str) -> list[Finding]:
        out: list[Finding] = []
        for rx in _PATTERNS:
            for m in rx.finditer(text):
                value = m.group(0)
                if value in _STOP:
                    continue
                out.append(Finding(m.start(), m.end(), "PER", value, priority=78))
        return out
