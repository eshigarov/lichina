# Бенчмарки и датасеты

Дата: 2026-12-08. Все цифры воспроизводимы командами из этого файла.

## 1. Внутренний синтетический корпус

```bash
python scripts/gen_corpus.py
python scripts/eval_corpus.py            # правила
python scripts/eval_corpus.py --ner      # правила + Natasha
```

254 кейса, 325 сущностей. Две части:

- **base** (286 сущностей): ИНН, СНИЛС, ОГРН, КПП, БИК, р/с, карта, паспорт,
  телефон, email, адрес, ФИО с отчеством.
- **hard** (39 сущностей): фамилия без имени, двусловное ФИО, организация с
  правовой формой + негативные контроли («Улица Садовая», «Иван-чай»).

| Режим | base | hard |
|---|---|---|
| правила | 1.000 / 1.000 | 0.000 / 1.000 |
| правила + NER | 1.000 / 1.000 | 1.000 / 1.000 |

**Этот корпус — не доказательство качества.** Он написан мной, и фильтры NER
подбирались на нём же. Он годится как регресс-тест, а не как внешняя оценка.

## 2. Внешний датасет: alrosait/pii-synthetic-ru

```bash
curl -sSL -o /tmp/ru_pii_synth.jsonl \
  https://huggingface.co/datasets/alrosait/pii-synthetic-ru/resolve/main/synthetic_pii.jsonl
python scripts/eval_external.py --path /tmp/ru_pii_synth.jsonl
python scripts/eval_external.py --path /tmp/ru_pii_synth.jsonl --ner
```

4 500 строк, MIT, только NAME и ADDRESS, 1 026 негативных примеров,
разметка span-level. Измерено на 3 474 строках с сущностями.

| Режим | тип | recall | precision |
|---|---|---:|---:|
| правила | ADR | 0.064 | 0.890 |
| правила | PER | 0.338 | 0.939 |
| правила | **итого** | **0.208** | **0.931** |
| + NER | ADR | 0.049 | 0.885 |
| + NER | PER | 0.889 | 0.766 |
| + NER | **итого** | **0.490** | **0.771** |

### Что это значит

1. **Синтетический 1.000 был переобучением.** На чужой разметке правила дают
   recall 0.208. Это честная отправная точка, а не провал: именно для этого
   внешний датасет и нужен.
2. **NER даёт +55 п.п. recall по ФИО** (0.338 → 0.889) и роняет precision
   (0.939 → 0.766) — почти вся потеря в границах спанов: Natasha отдаёт
   «Гришин», разметка ждёт «Гремислав Гришин».
3. **Адреса — главная дыра.** Recall 0.06. Наш regex требует «г. Город, ул. X, д. N»,
   а в датасете «г. Ухта, бул. Красногвардейская, д. 198, кв. 235» — «бул.» нет в
   списке маркеров. Это не тонкая настройка, а переписывание детектора адресов
   на цепочку адресных маркеров вместо одного шаблона.

## 3. Каталог датасетов (проверено 2026-12-08)

### Русский PII

| Датасет | Объём | Разметка | Лицензия | Годность |
|---|---|---|---|---|
| [alrosait/pii-synthetic-ru](https://huggingface.co/datasets/alrosait/pii-synthetic-ru) | 4 500 строк | NAME, ADDRESS, негативы | MIT | брать как основной eval по именам/адресам |
| [wolframko/russian-pii-66k](https://huggingface.co/datasets/wolframko/russian-pii-66k) | 65 652 строки, 10.7 МБ parquet | 17 типов: GIVENNAME, SURNAME, EMAIL, TELEPHONENUM, ACCOUNTNUM, CREDITCARDNUMBER, TAXNUM, SOCIALNUM, IDCARDNUM, DATEOFBIRTH, STREET, CITY, BUILDINGNUM, ZIPCODE, USERNAME, PASSWORD, DRIVERLICENSENUM | **не указана** | лучший по покрытию типов; лицензия не заявлена → только внутренние эксперименты, в продукт не тащить |
| [graviada/russian-ner-runne](https://huggingface.co/datasets/graviada/russian-ner-runne) | train/dev/test | PER, ORG, LOC (RuNNE) | не указана | для проверки имён/организаций, не PII-типов |

### Классические русские NER-корпуса

| Датасет | Лицензия | Что даёт |
|---|---|---|
| [dialogue-evaluation/factRuEval-2016](https://github.com/dialogue-evaluation/factRuEval-2016) | MIT | PER, ORG, LOC, должности; эталонная разметка |
| [nerel-ds/NEREL](https://github.com/nerel-ds/NEREL) | не в репозитории (смотреть условия статьи) | вложенные сущности, отношения, события |
| [ai-forever/ner-bert](https://github.com/ai-forever/ner-bert) | MIT | модели + ссылки на данные, baseline для сравнения |

### Мультиязычные синтетические (без русского)

| Датасет | Языки | Лицензия |
|---|---|---|
| [gretelai/synthetic_pii_finance_multilingual](https://huggingface.co/datasets/gretelai/synthetic_pii_finance_multilingual) | en, fr, de, nl, es, it | Apache-2.0 |
| [urchade/synthetic-pii-ner-mistral-v1](https://huggingface.co/datasets/urchade/synthetic-pii-ner-mistral-v1) | en, fr, it, de, es | Apache-2.0 |

Полезны как образец схемы разметки и методики генерации, но для русского не применимы.

### Чего в открытом доступе нет

Датасета с разметкой **российских идентификаторов** (ИНН, СНИЛС, ОГРН, КПП, БИК,
паспорт РФ) нет. Ни одного. Причина понятна: такие данные нельзя публиковать,
а синтезировать с валидными контрольными суммами никто не стал.

Поэтому для этих типов единственный путь — генерация: `Faker(locale="ru_RU")`
для имён/адресов/телефонов плюс собственные валидаторы контрольных сумм
(они уже есть в `src/lichina/detectors/checksums.py`). Наш `gen_corpus.py` —
ровно это, но его надо расширить до 50–100 тыс. примеров и вариативности форматов,
иначе он снова превратится в проверку самих себя.
