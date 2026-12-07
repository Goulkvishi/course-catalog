# Запросы Cypher, используемые приложением

В блоках приведены запросы из исходного кода. Все переменные с префиксом `$` передаются через официальный драйвер в качестве параметров.

## Инициализация и счётчик

[app/database.py](../app/database.py), функция `ensure_schema`:

```cypher
CREATE CONSTRAINT course_id_unique IF NOT EXISTS
FOR (c:Course) REQUIRE c.id IS UNIQUE
```

Запрос запускается при старте Flask и перед ручным наполнением. `IF NOT EXISTS` позволяет повторить инициализацию на существующем томе. Функция `count_courses` используется на странице состояния и внутри транзакции наполнения:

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
RETURN c
ORDER BY c.difficulty ASC, c.price DESC, c.id ASC
```

- `$title`, `$description`, `$category` содержат буквальные подстроки. `toLower` делает поиск регистронезависимым. Числовые параметры передаются целыми, а обе границы включаются.
- Пропущенный фильтр исключает соответствующее условие. Если активных фильтров нет, `WHERE` отсутствует. Несколько условий соединяются `AND`.
- Возможные выражения сортировки заданы в `SORT_EXPRESSIONS`. Для названия и категории используются `toLower(c.title)` и `toLower(c.category)`, для чисел используются свойства узла. Направление берётся из `SORT_DIRECTIONS`. При равных ключах итоговый порядок задаёт `c.id ASC`. По умолчанию действует `ORDER BY toLower(c.title) ASC, c.id ASC`.
- Flask получает уже отфильтрованные и упорядоченные строки. Длина выборки используется для счётчика каталога.

## CRUD

`get_course` получает один курс по строковому UUID:

```cypher
MATCH (c:Course {id: $id}) RETURN c
```

`create_course` создаёт узел. `$id` генерирует сервер, а `$properties` содержит шесть проверенных свойств курса:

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

[app/graph.py](../app/graph.py), `direct_requirements` и `direct_successors`. `$id` задаёт открытый курс. Прямые предварительные курсы находятся по исходящей связи, прямые последующие – по входящей.

```cypher
MATCH (:Course {id: $id})-[:REQUIRES]->(course:Course)
RETURN DISTINCT course
ORDER BY toLower(course.title), course.id
```

```cypher
MATCH (:Course {id: $id})<-[:REQUIRES]-(course:Course)
RETURN DISTINCT course
ORDER BY toLower(course.title), course.id
```

`all_requirements` и `all_successors` используют пути произвольной длины. `WITH course, min(length(path))` оставляет одну строку для каждого курса и вычисляет длину его кратчайшего пути. Neo4j сортирует по глубине, названию без учёта регистра и UUID. Flask объединяет соседние строки одинаковой глубины для отображения.

```cypher
MATCH path = (:Course {id: $id})-[:REQUIRES*1..]->(course:Course)
WITH course, min(length(path)) AS depth
RETURN course {.id, .title, .category, depth: depth} AS course
ORDER BY course.depth, toLower(course.title), course.id
```

```cypher
MATCH path = (:Course {id: $id})<-[:REQUIRES*1..]-(course:Course)
WITH course, min(length(path)) AS depth
RETURN course {.id, .title, .category, depth: depth} AS course
ORDER BY course.depth, toLower(course.title), course.id
```

`other_courses` формирует поля выбора предварительного, последующего и выбранного для поиска курса. Возвращаются UUID, название и категория других курсов:

```cypher
MATCH (course:Course)
WHERE course.id <> $id
RETURN course {.id, .title, .category} AS course
ORDER BY toLower(course.title), course.id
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
RETURN [n IN reverse(nodes(path)) | n {.id, .title, .category}] AS courses,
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
MERGE (a)-[:REQUIRES]->(b)
```

`delete_requirement` находит исходящую прямую связь указанной пары. `DELETE r` сохраняет узлы, а `relationships_deleted` сообщает, удалось ли удалить связь:

```cypher
MATCH (:Course {id: $source_id})-[r:REQUIRES]->
      (:Course {id: $prerequisite_id})
DELETE r
```

## Начальное наполнение

[scripts/seed.py](../scripts/seed.py), функция `populate`. В одной транзакции `count_courses` проверяет наличие курсов. При пустой выборке `$courses` передаётся как список словарей свойств, а `$dependencies` – как список пар UUID:

```cypher
UNWIND $courses AS properties CREATE (c:Course) SET c = properties
```

```cypher
UNWIND $dependencies AS dependency
MATCH (c:Course {id: dependency.course_id})
MATCH (p:Course {id: dependency.prerequisite_id})
MERGE (c)-[:REQUIRES]->(p)
```

`UNWIND` преобразует список параметра в строки. Скрипт сообщает число созданных узлов и связей по счётчикам Neo4j.
