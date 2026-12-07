# Каталог учебных курсов на Neo4j

Учебный проект магистерской курсовой работы по дисциплине «Реляционные и
нереляционные системы баз данных». На втором этапе доступен каталог с
добавлением, просмотром, редактированием и удалением курсов, фильтрацией и
сортировкой. Стартовая страница показывает состояние подключения к Neo4j.

Браузер отправляет HTTP-запрос Flask, Flask выполняет Cypher через официальный
драйвер Neo4j по протоколу Bolt и формирует страницу шаблоном Jinja2. Neo4j
хранит узлы `Course` и связи `(курс)-[:REQUIRES]->(предварительный курс)`.
Приложение рассчитано на последовательную работу одного пользователя на
локальном компьютере.

## Версии

| Компонент | Версия |
|---|---|
| Python | [3.12.16](https://hub.docker.com/_/python/tags?name=3.12.16-slim-bookworm), образ `python:3.12.16-slim-bookworm` |
| Neo4j Community Edition | [5.26.34 LTS](https://hub.docker.com/_/neo4j/tags?name=5.26.34-community), образ `neo4j:5.26.34-community` |
| Flask | [3.1.3](https://pypi.org/project/Flask/3.1.3/) |
| Jinja2 | [3.1.6](https://pypi.org/project/Jinja2/3.1.6/) |
| Neo4j Python Driver | [5.28.8](https://pypi.org/project/neo4j/5.28.8/) |
| Bootstrap | [5.3.8](https://getbootstrap.com/docs/5.3/getting-started/download/), CSS через jsDelivr |
| pytest | [8.4.2](https://pypi.org/project/pytest/8.4.2/), для тестов |

Для запуска нужны Docker с Linux-контейнерами и Docker Compose v2.
Python устанавливается в контейнере. При первой сборке нужен доступ к
Docker Hub и PyPI. Без доступа браузера к jsDelivr страницы и формы
сохраняют работоспособность и отображаются без оформления Bootstrap.

## Настройка и запуск

Выполните команды из корня проекта в PowerShell.

```powershell
Copy-Item .env.example .env
```

В `.env` укажите собственный пароль `NEO4J_PASSWORD` длиной от восьми
символов. При первом запуске с чистым томом оставьте `NEO4J_USER=neo4j`.
`NEO4J_URI=bolt://neo4j:7687` используется внутри Compose.

```powershell
docker compose up --build --wait
docker compose ps
```

Откройте [стартовую страницу](http://127.0.0.1:5000/). После подключения она
покажет число узлов `Course`, полученное запросом к Neo4j. У пустой базы
счётчик равен 0. При потере связи страница возвращает HTTP 503 и сообщает,
что данные недоступны. Кнопка «Открыть каталог» ведёт на
[страницу курсов](http://127.0.0.1:5000/courses).

[Neo4j Browser](http://127.0.0.1:7474/) подключается к
`bolt://127.0.0.1:7687` с пользователем и паролем из `.env`. Порты веб-приложения,
Neo4j Browser и Bolt опубликованы только на `127.0.0.1`. При конфликте можно
изменить порт хоста в `WEB_PORT`, `NEO4J_HTTP_PORT` или `NEO4J_BOLT_PORT`.
Пароль из `.env` задаёт начальные учётные данные при создании базы. Если том
уже инициализирован, используйте действующий пароль этого экземпляра.

После успешной проверки готовности Neo4j Flask при старте выполняет
`CREATE CONSTRAINT ... IF NOT EXISTS` для `Course.id`. Приложение использует
один драйвер и открывает короткую сессию для каждого запроса счётчика.
Флаг `--wait` дожидается готовности базы и успешного ответа стартовой страницы.

## Начальные данные

```powershell
docker compose exec -T web python -m scripts.seed
```

В пустой базе скрипт создаёт 40 курсов и 56 связей `REQUIRES` в одной
транзакции. Есть шесть направлений, пять уровней сложности и бесплатные
курсы. UUID вычисляются из постоянных ключей курсов. Если в базе уже есть
хотя бы один курс, скрипт сообщает о пропуске наполнения. Обновите стартовую
страницу после первого наполнения. Счётчик должен показать 40.

```powershell
docker compose down
```

Остановка удаляет контейнеры и сеть проекта. Именованный том `neo4j_data`
сохраняет записи для следующего запуска.

## Работа с каталогом

- По названию, описанию и категории выполняется поиск подстроки без учёта
  регистра. Для длительности, сложности и цены можно указать нижнюю или
  верхнюю границу независимо. Границы включаются в результат, включая цену 0.
- Выберите до пяти различных полей сортировки с нужным направлением.
  Приоритеты идут слева направо по номерам. Пустые позиции пропускаются.
  По умолчанию курсы отсортированы по названию. При совпадении ключей
  Neo4j упорядочивает записи по UUID.
- «Применить» сохраняет параметры в URL. Порядок повторяющихся параметров
  `sort` задаёт приоритеты, например `sort=duration:asc&sort=price:desc`.
  «Сбросить» очищает фильтры и возвращает порядок по умолчанию.
- Название в таблице открывает страницу курса. Добавление и редактирование
  используют одну форму. После ошибки она сохраняет введённые значения.
  Удаление выполняется после подтверждения. При возврате в каталог и после
  успешной записи сохраняются фильтры и сортировка.

Фильтры объединяются через `AND` в `WHERE`, а сортировка выполняется в
`ORDER BY` того же Cypher-запроса. Flask подставляет значения как параметры,
выбирает выражения сортировки из белого списка и считает количество строк
готовой выборки.

## Проверки второго этапа

Запустите тесты из корня проекта в отдельном окне PowerShell. Команды создают
уникальный тестовый Compose-проект с отдельной сетью, паролем и именованным
томом. При необходимости подберите свободные порты.

```powershell
$suffix = [guid]::NewGuid().ToString('N').Substring(0, 8)
$env:CATALOG_TEST_PROJECT = "course-catalog-stage2-check-$suffix"
$env:NEO4J_USER = 'neo4j'
$env:NEO4J_PASSWORD = [guid]::NewGuid().ToString('N')
$env:CATALOG_TEST_PASSWORD = $env:NEO4J_PASSWORD
$env:NEO4J_HTTP_PORT = '17475'
$env:NEO4J_BOLT_PORT = '17688'
docker compose -p $env:CATALOG_TEST_PROJECT up --wait neo4j
docker run --rm --network "$($env:CATALOG_TEST_PROJECT)_default" `
  -e CATALOG_TEST_PROJECT -e CATALOG_TEST_PASSWORD `
  --mount "type=bind,source=$($PWD.Path),target=/workspace,readonly" `
  -w /workspace -e PYTHONDONTWRITEBYTECODE=1 python:3.12.16-slim-bookworm `
  sh -c 'python -m pip install -q -r requirements-dev.txt && python -m pytest -q -p no:cacheprovider'
docker compose -p $env:CATALOG_TEST_PROJECT down
```

Автотесты подключаются к Neo4j по внутреннему имени тестового контейнера
и проверяют, что база пуста, прежде чем записать тестовые курсы.
Без тестовых переменных интеграционные проверки пропускаются.

### Фактические результаты

На отдельной Neo4j прошли 39 тестов, включая 2 проверки исходного набора.
Проверены CRUD, сохранение UUID и связей при редактировании, удаление связей
выбранного курса, граничные значения фильтров, сортировка в обоих направлениях,
комбинация всех шести фильтров с пятью критериями и состояние URL.
Отдельный прогон подтвердил отказ тестов от записи в заполненную базу.
При остановке Neo4j каталог вернул HTTP 503 с сообщением о недоступности.

Для повторения проверки в браузере наполните отдельную базу и найдите
«Основы Python» по названию, описанию «переменные», категории
«Программирование», длительности 24 ч, сложности 1 и цене до 0 руб.
Задайте два приоритета, по длительности и по цене. В проверке каталог
показал один курс. После обновления страницы и возврата из карточки
фильтры и сортировка сохранились. В браузере также проверены ошибка при
отрицательной цене, сохранение и редактирование временного курса, экран
подтверждения удаления и сброс фильтров. Временный курс удалён отдельным
POST-запросом. После удаления в тестовом экземпляре осталось 40 курсов
и 56 связей из исходного набора.

## Проверки первого этапа

Проверки исходного набора можно выполнить в одноразовом контейнере
из корня проекта.

```powershell
docker run --rm --mount "type=bind,source=$($PWD.Path),target=/workspace,readonly" `
  -w /workspace -e PYTHONDONTWRITEBYTECODE=1 python:3.12.16-slim-bookworm `
  sh -c 'python -m pip install -q -r requirements-dev.txt && python -m pytest -q -p no:cacheprovider tests/test_seed_data.py'
```

Для проверки с настоящей Neo4j используйте отдельное имя Compose-проекта
и свободные порты. Следующие команды выполните в отдельном окне PowerShell
после настройки `.env`.

```powershell
$env:WEB_PORT = '15000'
$env:NEO4J_HTTP_PORT = '17474'
$env:NEO4J_BOLT_PORT = '17687'
docker compose -p course-catalog-check config --quiet
docker compose -p course-catalog-check up --build --wait
docker compose -p course-catalog-check exec -T web python -m scripts.seed
docker compose -p course-catalog-check exec -T web python -m scripts.seed
```

В новом проверочном проекте ожидаются 0 курсов до наполнения и 40 после
него на странице `http://127.0.0.1:15000/`. При втором вызове скрипт должен
сообщить о пропуске. В Neo4j Browser на порту 17474 укажите
`bolt://127.0.0.1:17687` и выполните запросы по одному.

```cypher
SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties
WHERE name = 'course_id_unique'
RETURN type, labelsOrTypes, properties;

MATCH (c:Course) RETURN count(c) AS courses;  // 40
MATCH ()-[r:REQUIRES]->() RETURN count(r) AS relationships;  // 56
MATCH p = (c:Course)-[:REQUIRES*1..]->(c)
RETURN count(p) AS cycles;  // 0

MATCH p = (:Course)-[:REQUIRES*1..]->(:Course)
RETURN max(length(p)) AS max_depth;  // минимум 4

MATCH (p:Course)<-[:REQUIRES]-(c:Course)
WITH p, count(c) AS dependents
WHERE dependents > 1
RETURN p.title, dependents ORDER BY dependents DESC;  // есть результаты

MATCH path = (:Course {title: 'Структуры данных на Python'})
             -[:REQUIRES*1..]->(:Course {title: 'Основы Python'})
RETURN count(path) AS paths;  // 2
```

Для проверки отказа выполните `docker compose -p course-catalog-check stop neo4j`.
При обновлении страницы ожидается HTTP 503. Команда
`docker compose -p course-catalog-check up --wait neo4j` восстанавливает
подключение и счётчик. Для проверки тома выполните
`docker compose -p course-catalog-check down`, затем
`docker compose -p course-catalog-check up --wait`. Страница должна вновь
показать 40 курсов. После проверки остановите проект командой
`docker compose -p course-catalog-check down`.

### Фактические результаты

Проверки выполнены в изолированном Compose-проекте на Docker Engine 28.5.1
и Compose 2.40.2. Pytest выполнил 2 теста. Запросы к Neo4j подтвердили
40 курсов, 56 связей, отсутствие циклов и максимальную глубину 8 переходов.
У 17 курсов более одного прямого зависимого курса. От «Структур данных на
Python» к «Основам Python» ведут два пути. Neo4j отклонила дублирующий UUID.
Повторное наполнение сохранило количество записей и ручную правку описания.
Стартовая страница по HTTP вернула 200 и показала 0 курсов до наполнения и
40 после него. При остановке Neo4j страница вернула 503, а после запуска базы
снова показала 40 курсов. После `down` и `up --wait` все 40 курсов сохранились,
повторный вызов seed снова пропустил наполнение.

## Структура проекта

| Файл или каталог | Назначение |
|---|---|
| `run.py`, `app/__init__.py` | Инициализация схемы и запуск Flask, управление временем жизни драйвера |
| `app/database.py` | Подключение, ограничение уникальности и запрос подсчёта |
| `app/routes.py`, `app/templates/` | Маршруты, перенос состояния каталога и HTML-страницы |
| `app/repository.py` | Запросы Cypher для каталога и операций с курсами |
| `app/validation.py` | Правила проверки формы, фильтров и сортировки |
| `scripts/seed.py`, `scripts/seed_data.py` | Транзакционное наполнение и демонстрационный набор |
| `tests/test_seed_data.py`, `tests/test_catalog.py` | Проверки набора данных и интеграционные проверки каталога |
| `Dockerfile`, `compose.yaml`, `.env.example` | Сборка, запуск и шаблон настроек |
| `requirements.txt`, `requirements-dev.txt` | Версии зависимостей приложения и тестов |
| `SPEC.md`, `AGENTS.md` | Техническое задание и инструкции разработки |
