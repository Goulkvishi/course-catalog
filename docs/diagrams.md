# Диаграммы Mermaid

Три блока содержат исходники Mermaid. Диаграммы относятся к локальному приложению и его учебному сценарию. [Синтаксис Mermaid flowchart](https://mermaid.js.org/syntax/flowchart.html).

## Компоненты

```mermaid
flowchart LR
    browser["Браузер студента"]
    subgraph compose["Docker Compose"]
        subgraph web["Сервис web"]
            flask["Flask: маршруты и валидация"]
            template["Jinja2, локальные стили и автодополнение"]
            driver["Официальный Python-драйвер"]
            seed["CLI: seed, generate, import_dataset"]
            flask --> template
            flask --> driver
            seed --> driver
        end
        neo4j["Сервис neo4j: Neo4j Community Edition"]
        volume[("Том neo4j_data")]
        driver -->|Bolt, Cypher| neo4j
        neo4j -->|данные в /data| volume
    end
    files["CSV версии 2 и JSON-отчёт"]
    browser -->|HTML и JSON на loopback| flask
    files <-->|локальное подключение для импорта| seed
```

Команда наполнения выполняется отдельно, в том же контейнере `web`. Драйвер Flask живёт в процессе приложения, а команда наполнения открывает собственный экземпляр драйвера.

## Графовая модель

```mermaid
flowchart LR
    source["Course D: id, title, source_prerequisite_logic"]
    a["Course A"]
    b["Course B"]
    c["Course C"]
    x["Course X"]
    y["Course Y"]
    source -->|"REQUIRES · mandatory · groups [0]"| a
    source -->|"REQUIRES · alternative · groups [1]"| b
    source -->|"REQUIRES · alternative · groups [1]"| c
    source -->|"REQUIRES · alternative · groups [2]"| x
    source -->|"REQUIRES · alternative · groups [2]"| y
```

Только `id` и `title` обязательны. Здесь `D` требует `A AND (B OR C) AND (X OR Y)`. Стрелки Neo4j идут от последующего курса к предварительному. Карточка показывает цепочки в порядке изучения. [Описание модели](data-model.md).

## Варианты использования

```mermaid
flowchart LR
    student["Студент"]
    subgraph app["Каталог учебных курсов"]
        list(["Просмотреть и отфильтровать каталог"])
        sort(["Выбрать порядок сортировки"])
        resetFilters(["Сбросить фильтры"])
        resetSort(["Сбросить сортировку"])
        detail(["Открыть карточку курса"])
        create(["Добавить курс"])
        edit(["Редактировать курс"])
        delete(["Подтвердить удаление курса"])
        prerequisites(["Добавить или удалить прямой предварительный курс"])
        successors(["Добавить или удалить прямой последующий курс"])
        traverse(["Просмотреть полные списки по глубине"])
        chains(["Найти цепочки в обоих направлениях"])
        lookup(["Найти курс по названию, категории или коду"])
        original(["Прочитать исходные условия и группы"])
    end
    student --- list
    student --- sort
    student --- resetFilters
    student --- resetSort
    student --- detail
    student --- create
    student --- edit
    student --- delete
    student --- prerequisites
    student --- successors
    student --- traverse
    student --- chains
    student --- lookup
    student --- original
```

Диаграмма показывает действия одного пользователя. Управление связями и поиск цепочек находятся в карточке курса.
