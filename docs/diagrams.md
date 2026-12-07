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

Каждый узел `Course` содержит `id`, `title`, `description`, `category`, `duration`, `difficulty` и `price`. Связь идёт от зависимого курса к предварительному. В примере четыре узла образуют две разные цепочки к общей цели. [Описание модели](data-model.md).

## Варианты использования

```mermaid
flowchart LR
    student["Студент"]
    subgraph app["Каталог учебных курсов"]
        list(["Просмотреть и отфильтровать каталог"])
        sort(["Выбрать порядок сортировки"])
        detail(["Открыть карточку курса"])
        create(["Добавить курс"])
        edit(["Редактировать курс"])
        delete(["Подтвердить удаление курса"])
        relations(["Добавить или удалить зависимость"])
        traverse(["Просмотреть предварительные и зависимые курсы"])
        chains(["Найти направленные цепочки"])
    end
    student --- list
    student --- sort
    student --- detail
    student --- create
    student --- edit
    student --- delete
    student --- relations
    student --- traverse
    student --- chains
```

Диаграмма показывает действия одного пользователя. Управление связями и поиск цепочек находятся в карточке курса.
