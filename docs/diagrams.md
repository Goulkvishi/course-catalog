# Диаграммы Mermaid

Три блока содержат исходники Mermaid. Диаграммы относятся к локальному приложению и его учебному сценарию. [Синтаксис Mermaid flowchart](https://mermaid.js.org/syntax/flowchart.html).

## Компоненты

```mermaid
flowchart LR
    browser["Браузер студента"]
    subgraph compose["Docker Compose"]
        subgraph web["Сервис web"]
            flask["Flask: маршруты и валидация"]
            template["Jinja2 и локальные стили"]
            driver["Официальный Python-драйвер"]
            seed["Ручное наполнение scripts.seed"]
            flask --> template
            flask --> driver
            seed --> driver
        end
        neo4j["Сервис neo4j: Neo4j Community Edition"]
        volume[("Том neo4j_data")]
        driver -->|Bolt, Cypher| neo4j
        neo4j -->|данные в /data| volume
    end
    browser -->|HTTP на loopback| flask
```

Команда наполнения выполняется отдельно, в том же контейнере `web`. Драйвер Flask живёт в процессе приложения, а команда наполнения открывает собственный экземпляр драйвера.

## Графовая модель

```mermaid
flowchart LR
    source["Course: Структуры данных на Python"]
    left["Course: Основы алгоритмов"]
    right["Course: Объектно-ориентированный Python"]
    target["Course: Основы Python"]
    source -->|REQUIRES| left
    source -->|REQUIRES| right
    left -->|REQUIRES| target
    right -->|REQUIRES| target
```

Каждый узел `Course` содержит `id`, `title`, `description`, `category`, `duration`, `difficulty` и `price`. Связь идёт от последующего курса к предварительному. В примере четыре узла образуют две разные цепочки к общей цели. В интерфейсе стрелки цепочек показывают порядок изучения. [Описание модели](data-model.md).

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
```

Диаграмма показывает действия одного пользователя. Управление связями и поиск цепочек находятся в карточке курса.
