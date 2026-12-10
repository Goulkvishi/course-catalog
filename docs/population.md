# Наполнение отдельных экземпляров Neo4j

Используйте разные имена Compose-проектов и разные порты. У каждого проекта будет собственный том `<имя>_neo4j_data`. Контейнеры можно остановить командой `down` с теми же параметрами проекта. Том сохранится.

| Набор | Имя проекта | WEB_PORT | NEO4J_HTTP_PORT | NEO4J_BOLT_PORT |
|---|---|---:|---:|---:|
| Демонстрация | `catalog-demo` | 5000 | 7474 | 7687 |
| Синтетика | `catalog-synthetic` | 5010 | 7484 | 7697 |
| Университетский каталог | `catalog-real` | 5020 | 7494 | 7707 |
| Автотесты | `course-catalog-stage3-check-<суффикс>` | 5030, если нужен Flask | 17476 | 17689 |

Для первых трёх проектов скопируйте `.env.example` в отдельные `.env.demo`, `.env.synthetic`, `.env.real`. Задайте в них соответствующие порты и уникальные пароли длиной от 8 символов. Для тестов используйте [отдельный сценарий](testing.md#как-повторить-автотесты).

## Демонстрационный набор

```powershell
docker compose -p catalog-demo --env-file .env.demo up --build --wait
docker compose -p catalog-demo --env-file .env.demo exec -T web python -m scripts.seed
```

Это исходные 40 курсов и 56 обязательных связей. Старые связи без `kind` приложение тоже показывает как обязательные.

## Синтетический набор

```powershell
docker compose -p catalog-synthetic --env-file .env.synthetic up --build --wait
docker compose -p catalog-synthetic --env-file .env.synthetic exec -T web python -m scripts.generate --count 10000 --seed 42
```

| Параметр | Назначение | По умолчанию |
|---|---|---:|
| `--count` | Количество курсов | 1000 |
| `--categories` | Число направлений до независимого пропуска значений | до 8 |
| `--max-prerequisites` | Верхняя граница прямых предварительных курсов | 3 |
| `--max-depth` | Верхняя граница числа переходов в пути | 6 |
| `--missing-rate` | Вероятность пропуска каждого необязательного свойства | 0.2 |
| `--alternative-rate` | Вероятность альтернативного типа связи | 0.15 |
| `--seed` | Начальное значение генератора и часть стабильного идентификатора | 42 |

`--help` показывает параметры. Внутри небольших независимых групп связи идут из очередного слоя в предыдущий. Это ограничивает глубину и плотность. При достаточном размере и допуске по глубине и числу связей в группе есть два пути к одному предварительному курсу. В полных группах остаются изолированные курсы. Вероятности влияют на распределение, поэтому видимые категории и доли могут отличаться от параметров на малом наборе. Одинаковые параметры воспроизводят UUID, свойства и рёбра.

При сравнении 1 000 и 10 000 курсов используйте отдельное имя проекта для каждого набора и свободные порты. Приложение хранит результат только в Neo4j. Скрипты передают строки пакетами по 1 000 через `UNWIND` в общей транзакции. Генератор и импортёр завершаются с ошибкой при обнаружении существующего узла. Seed также пропускает наполнение.

## Университетский датасет

Разместите файлы версии 2 в `datasets/curriculum-corpus-v2/` относительно корня репозитория. Подключите исходники для чтения, а отчёты сохраняйте в `.local-data/`. [Список файлов и получение датасета](../datasets/README.md)

Из корня проекта в PowerShell подготовьте пути и выполните dry-run.

```powershell
$source = (Resolve-Path -LiteralPath 'datasets/curriculum-corpus-v2').Path
New-Item -ItemType Directory -Force -Path '.local-data' | Out-Null
$reports = (Resolve-Path -LiteralPath '.local-data').Path
$real = @('compose', '-p', 'catalog-real', '--env-file', '.env.real')
docker @real build web
docker @real run --rm --no-deps -T -v "${source}:/dataset:ro" -v "${reports}:/reports" web python -m scripts.import_dataset /dataset --limit 1000 --dry-run --report /reports/dry-run.json
```

Dry-run полностью разбирает, проверяет и очищает поднабор без подключения к Neo4j. Затем запустите отдельную пустую базу и выполните один из трёх вариантов импорта:

```powershell
docker @real up --build --wait
docker @real run --rm --no-deps -T -v "${source}:/dataset:ro" -v "${reports}:/reports" web python -m scripts.import_dataset /dataset --limit 1000 --report /reports/limited.json
docker @real run --rm --no-deps -T -v "${source}:/dataset:ro" -v "${reports}:/reports" web python -m scripts.import_dataset /dataset --institution uaeu --edition 2025_2026 --report /reports/edition.json
docker @real run --rm --no-deps -T -v "${source}:/dataset:ro" -v "${reports}:/reports" web python -m scripts.import_dataset /dataset --report /reports/full.json
```

Выполняйте варианты на разных пустых томах. `--institution` принимает имя учреждения или часть `dataset` до `@`, а `--edition` – точную редакцию из CSV. При заданном лимите программа начинает со связных курсов в выбранной области и обходит соседей в устойчивом порядке. Все допустимые рёбра внутри поднабора рассматриваются при очистке. Отчёт отдельно отмечает зависимости через границу поднабора. При отсутствии `--report` JSON выводится в stdout. [Источник и правила очистки](dataset.md)
