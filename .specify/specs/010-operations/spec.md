# Спека 010 — эксплуатация: метрики, compose+Postgres, Helm

Статус: Converged locally (2026-12-09)

## Проблема

Шлюз, который нельзя наблюдать и развернуть, остаётся демо. Не было ни метрик,
ни способа поднять несколько инстансов одной командой, ни чарта.

## Результат

- `GET /metrics` в формате Prometheus.
- `docker-compose.postgres.yml` — оверрайд с Postgres и готовым DSN.
- Helm-чарт с гвардом на реплики.

## Критерии приёмки

| # | Критерий | Проверка |
|---|---|---|
| AC1 | Запрос увеличивает `lichina_requests_total` и `lichina_entities_total` | `test_chat_request_is_counted` |
| AC2 | В метриках нет значений ПДн | `test_metrics_never_contain_values` |
| AC3 | Блокировка политикой считается отдельно, запрос до провайдера не идёт | `test_blocked_request_is_counted` |
| AC4 | Compose с Postgres: запрос проходит, строки в БД, плейнтекста нет | живой прогон (ниже) |
| AC5 | Чарт проходит `helm lint` и рендерится | `helm lint` → 0 failed |
| AC6 | Чарт не даёт 2 реплики без DSN | `helm template --set replicaCount=2` → fail |

## Доказательства

**Compose + Postgres (живой прогон):**

```
health: {"status":"ok"}
chat:   Echo: Клиент Петров Иван Сергеевич, ИНН 7707083893
rows:   2
kinds:  INN, PER
plaintext_in_db: 0
```

**Helm:**

```
$ helm lint deploy/helm/lichina
1 chart(s) linted, 0 chart(s) failed
```

Гвард: `helm template --set replicaCount=2` без DSN падает с сообщением про SQLite.

## Решения

- **Метрики без `prometheus_client`.** Нужны четыре серии; библиотека добавила бы
  зависимость и свой жизненный цикл. Счётчики под одним локом дешевле.
- **Кардинальность.** Метка `dossier` ограничена числом досье, а не пользователей;
  значения и токены в метки не попадают никогда.
- **Гвард в чарте, а не в документации.** Если можно случайно поставить две реплики на
  SQLite — кто-то поставит. Лучше упасть на рендере.
