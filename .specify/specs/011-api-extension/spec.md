# Спека 011 — API для инструментов и браузерное расширение (ручной режим)

Статус: Converged locally (2026-12-09)

## Проблема

Люди работают в веб-чатах, а не через curl. При этом перехватывать их сетевые вызовы —
значит разбирать проприетарные протоколы, которые ломаются на каждом релизе UI.
Нужен честный режим, который не врёт про надёжность.

## Результат

- `POST /api/mask` и `POST /api/restore` — маскирование строки без вызова модели.
- MV3-расширение без content scripts: вставил → замаскировал → скопировал → восстановил.

## Критерии приёмки

| # | Критерий | Проверка |
|---|---|---|
| AC1 | `/api/mask` не ходит к провайдеру и не содержит значений | `test_mask_then_restore` (`captured == []`) |
| AC2 | Круг mask→restore возвращает исходный текст | тот же тест |
| AC3 | Досье изолированы: разные токены → разные суррогаты | `test_mask_respects_dossier_isolation` |
| AC4 | API требует токен, отклоняет не-строку | `test_api_requires_auth`, `test_api_rejects_non_string` |
| AC5 | Логика расширения работает против живого шлюза | `node --test extension/logic.test.mjs` — 7 passed |
| AC6 | Чужое досье даёт 403, пустое — берётся из токена | тест `explicit foreign dossier is rejected` |
| AC7 | У расширения минимальные права: storage + localhost | `manifest.json` |

## Доказательства

**Node-тесты против живого шлюза (реальный HTTP, не мок):**

```
✔ mask hides the values and reports counts
✔ roundtrip restores the original text
✔ same value keeps the same surrogate
✔ bad token is rejected
✔ explicit foreign dossier is rejected
✔ settings validation
✔ entity formatting is stable
tests 7 / pass 7 / fail 0
```

**pytest:** 112 passed, 2 skipped.

## Решение: ручной режим вместо перехвата

Перехват `chat.openai.com` и подобных — это обратная разработка внутренних эндпоинтов
и их стриминга. Оно ломается при каждом релизе, а проверить его можно только в живом
браузере. Поэтому расширение — инструмент, который вызывают осознанно. Это хуже по
удобству и честнее по надёжности; в README это написано прямо.

## Вне скоупа

- Content scripts и перехват страниц.
- Автозаполнение полей на сайтах.
- Публикация в Chrome Web Store (нужны ревью, политика приватности, иконки).
