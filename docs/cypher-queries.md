# Запросы Cypher, используемые приложением

В блоках приведены запросы из исходного кода. Все переменные с префиксом `$` передаются через официальный драйвер в качестве параметров.

## Инициализация и счётчик

[app/database.py](../app/database.py), функция `ensure_schema`:

```cypher
CREATE CONSTRAINT course_id_unique IF NOT EXISTS
FOR (c:Course) REQUIRE c.id IS UNIQUE
```

Запрос запускается при старте Flask и перед ручным наполнением. `IF NOT EXISTS` позволяет повторить инициализацию на существующем томе. Функция `count_courses` используется на странице состояния:

```cypher
MATCH (c:Course) RETURN count(c) AS total
```

Проверка готовности сервиса Neo4j в [compose.yaml](../compose.yaml) выполняет `RETURN 1` через `cypher-shell` с подключением к базе `neo4j`.

## Каталог

[app/repository.py](../app/repository.py), функция `list_courses`. Для всех активных фильтров и сортировки `sort=difficulty:asc&sort=price:desc` формируется такой запрос:

```cypher
MATCH (c:Course)
WHERE toLower(c.title) CONTAINS toLower($title)
  AND toLower(c.description) CONTAINS toLower($description)
  AND toLower(c.category) CONTAINS toLower($category)
  AND c.duration >= $duration_min AND c.duration <= $duration_max
  AND c.difficulty >= $difficulty_min AND c.difficulty <= $difficulty_max
  AND c.price >= $price_min AND c.price <= $price_max
RETURN c {.id, .title, .category, .duration, .difficulty, .price,
          .source_code, .source_institution, .source_edition} AS course
ORDER BY c.difficulty IS NULL ASC, c.difficulty ASC, c.price IS NULL ASC, c.price DESC, c.id ASC
SKIP $offset LIMIT $limit
```

- `$title`, `$description`, `$category` содержат буквальные подстроки. `toLower` делает поиск регистронезависимым. Числовые параметры передаются целыми, а обе границы включаются.
- Пропущенный фильтр исключает соответствующее условие. Если активных фильтров нет, `WHERE` отсутствует. Несколько условий соединяются `AND`. Активный предикат с отсутствующим свойством не пропускает строку.
- Возможные выражения сортировки заданы в `SORT_EXPRESSIONS`. Для названия и категории используются `toLower(c.title)` и `toLower(c.category)`, для чисел используются свойства узла. Направление берётся из `SORT_DIRECTIONS`. При равных ключах итоговый порядок задаёт `c.id ASC`. По умолчанию действует `ORDER BY toLower(c.title) ASC, c.id ASC`.
- `IS NULL ASC` применяется перед каждым необязательным ключом. Для счётчика используется отдельный `RETURN count(c) AS total` с тем же `MATCH/WHERE`. В браузер передаётся до 100 отсортированных строк на страницу.

## CRUD

`get_course` получает один курс по строковому UUID:

```cypher
MATCH (c:Course {id: $id}) RETURN c
```

`create_course` создаёт узел. `$id` генерирует сервер, а `$properties` содержит проверенные редактируемые поля. `null` в карте означает отсутствие свойства, в том числе при очистке поля:

```cypher
CREATE (c:Course {id: $id}) SET c += $properties
```

`update_course` ищет курс по тому же UUID. `$properties` формируется в `validate_course` и содержит только редактируемые поля. Запрос возвращает прежний идентификатор при успехе:

```cypher
MATCH (c:Course {id: $id})
SET c += $properties
RETURN c.id AS id
```

`delete_course` удаляет выбранный узел и его связи. Счётчик `nodes_deleted` подтверждает результат:

```cypher
MATCH (c:Course {id: $id}) DETACH DELETE c
```

## Графовые запросы

`repository.find_source_courses` подбирает карточки для кодов из исходных требований. Параметры `$institution`, `$dataset` и `$edition` задают область исходного курса. Несколько совпадений дают строку с пустой карточкой, отсутствие совпадений не даёт строки. Запрос используется только для отображения.

```cypher
MATCH (c:Course {source_institution: $institution, source_dataset: $dataset,
                 source_edition: $edition})
WHERE c.source_code IN $codes
WITH c.source_code AS code, collect(c {.id, .title}) AS matches
RETURN code, CASE WHEN size(matches) = 1 THEN head(matches) END AS course
```

[app/graph.py](../app/graph.py), `direct_requirements` и `direct_successors`. `$id` задаёт открытый курс. Прямые предварительные курсы находятся по исходящей связи, прямые последующие – по входящей.

```cypher
MATCH (:Course {id: $id})-[r:REQUIRES]->(c:Course)
RETURN c {.id, .title, .category, kind: coalesce(r.kind, 'mandatory'),
          .source_code, .source_institution, .source_edition, groups: r.groups} AS course
ORDER BY toLower(course.title), course.id
```

```cypher
MATCH (:Course {id: $id})<-[r:REQUIRES]-(c:Course)
RETURN c {.id, .title, .category, kind: coalesce(r.kind, 'mandatory'),
          .source_code, .source_institution, .source_edition, groups: r.groups} AS course
ORDER BY toLower(course.title), course.id
```

`all_requirements` и `all_successors` используют пути произвольной длины. `WITH course, min(length(path))` оставляет одну строку для каждого курса и вычисляет длину его кратчайшего пути. Neo4j сортирует по глубине, названию без учёта регистра и UUID. Flask объединяет соседние строки одинаковой глубины для отображения.

```cypher
MATCH path = (:Course {id: $id})-[:REQUIRES*1..]->(course:Course)
WITH course, min(length(path)) AS depth
RETURN course {.id, .title, .category, .source_code, depth: depth} AS course
ORDER BY course.depth, toLower(course.title), course.id
```

```cypher
MATCH path = (:Course {id: $id})<-[:REQUIRES*1..]-(course:Course)
WITH course, min(length(path)) AS depth
RETURN course {.id, .title, .category, .source_code, depth: depth} AS course
ORDER BY course.depth, toLower(course.title), course.id
```

`repository.suggest_courses` обслуживает три поля выбора. `CONTAINS` ищет и полный UUID, и подстроку. Условие `ENDS WITH` распознаёт сокращённый идентификатор с начальным символом `…`, который показывает интерфейс. 21-я строка сигнализирует о продолжении, в клиент отправляется не более 20 записей.

```cypher
WITH toLower($term) AS term
MATCH (c:Course)
WHERE c.id <> $current AND
      (toLower(c.title) CONTAINS term OR
       toLower(c.category) CONTAINS term OR
       toLower(c.source_code) CONTAINS term OR
       toLower(c.id) CONTAINS term OR
       (term STARTS WITH '…' AND size(term) > 1 AND
        toLower(c.id) ENDS WITH substring(term, 1)))
RETURN c {.id, .title, .category, .source_code, .source_institution, .source_edition} AS course
ORDER BY toLower(c.title), c.id
SKIP $offset LIMIT $limit
```

`dependency_paths` ищет направленные пути между открытым курсом `$course_id` и выбранным `$selected_id`. Каждый из запросов в `UNION ALL` идёт только по стрелкам `REQUIRES`. `reverse(nodes(path))` разворачивает найденный путь в порядок изучения. `length(path)` задаёт первичный критерий сортировки. `$limit` равен 51, а дополнительная строка сообщает интерфейсу о продолжении после 50-й цепочки.

```cypher
MATCH (current:Course {id: $course_id}),
      (selected:Course {id: $selected_id})
WHERE current <> selected
CALL (current, selected) {
    MATCH path = (current)-[:REQUIRES*1..]->(selected)
    RETURN path
    UNION ALL
    MATCH path = (selected)-[:REQUIRES*1..]->(current)
    RETURN path
}
RETURN [n IN reverse(nodes(path)) | n {.id, .title, .category, .source_code}] AS courses,
       [r IN reverse(relationships(path)) | coalesce(r.kind, 'mandatory')] AS kinds,
       length(path) AS hops
ORDER BY hops, [n IN courses | n.title], [n IN courses | n.id]
LIMIT $limit
```

## Изменение связей

`add_requirement` получает UUID последующего курса `$source_id` и предварительного курса `$prerequisite_id`. Порядок пары задаёт `routes.requirement_endpoints` для добавления и удаления. Для входящих связей открытый курс становится `$prerequisite_id`. Если одного из узлов нет, `MATCH` возвращает пустой результат. Если путь от `b` к `a` существует, новая связь `a → b` замкнула бы цикл.

```cypher
MATCH (a:Course {id: $source_id}), (b:Course {id: $prerequisite_id})
RETURN CASE
    WHEN a = b THEN 'self'
    WHEN EXISTS { MATCH (a)-[:REQUIRES]->(b) } THEN 'duplicate'
    WHEN EXISTS { MATCH (b)-[:REQUIRES*1..]->(a) } THEN 'cycle'
    ELSE 'allowed'
END AS status
```

При результате `allowed` в той же транзакции выполняется:

```cypher
MATCH (a:Course {id: $source_id}), (b:Course {id: $prerequisite_id})
CREATE (a)-[:REQUIRES {kind: $kind}]->(b)
```

`delete_requirement` находит исходящую прямую связь указанной пары. `DELETE r` сохраняет узлы, а `relationships_deleted` сообщает, удалось ли удалить связь:

```cypher
MATCH (:Course {id: $source_id})-[r:REQUIRES]->
      (:Course {id: $prerequisite_id})
DELETE r
```

## Начальное наполнение

[scripts/seed.py](../scripts/seed.py), функция `populate`. `MATCH (n) RETURN 1 LIMIT 1` проверяет пустоту базы в той же транзакции. При пустой выборке `$courses` передаётся как список карт свойств, а `$dependencies` хранит пары UUID и свойства рёбер:

```cypher
UNWIND $courses AS properties CREATE (c:Course) SET c = properties
```

```cypher
UNWIND $dependencies AS dependency
MATCH (c:Course {id: dependency.course_id})
MATCH (p:Course {id: dependency.prerequisite_id})
MERGE (c)-[r:REQUIRES]->(p)
SET r.kind = coalesce(dependency.kind, 'mandatory'), r.groups = dependency.groups
```

`UNWIND` преобразует список параметра в строки. Батчи по 1000 записей исполняются в общей транзакции. Несовпадение числа записанных и ожидаемых объектов прерывает транзакцию.
