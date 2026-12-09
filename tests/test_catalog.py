import re
from html import unescape
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID

import pytest

from app import create_app
from app.database import DATABASE

COURSES = [
    {
        "id": str(UUID(int=index)),
        "title": title,
        "description": description,
        "category": category,
        "duration": duration,
        "difficulty": difficulty,
        "price": price,
    }
    for index, (title, description, category, duration, difficulty, price)
    in enumerate([
        ("альфа [ввод].", "Задачи по Python", "Данные", 10, 1, 0),
        ("Альфа [ввод].", "ЗАДАЧИ по Python", "данные", 10, 1, 0),
        ("Альфа [ввод]. Практика", "Задачи и отчёты", "Данные", 10, 1, 90),
        ("бета", "Отчёты и таблицы", "Веб", 20, 2, 1000),
        ("Гамма", "Графы и таблицы", "Веб", 30, 3, 200),
        ("Дельта", "Архив", "Программирование", 40, 5, 400),
    ], start=1)
]


@pytest.fixture(scope="module")
def driver(isolated_driver):
    try:
        with isolated_driver.session(database=DATABASE) as session:
            session.run(
                "UNWIND $rows AS row CREATE (c:Course) SET c = row",
                rows=COURSES,
            ).consume()
        yield isolated_driver
    finally:
        with isolated_driver.session(database=DATABASE) as session:
            session.run(
                "MATCH (c:Course) WHERE c.id IN $ids DETACH DELETE c",
                ids=[course["id"] for course in COURSES],
            ).consume()


@pytest.fixture
def client(driver):
    app = create_app(driver)
    app.testing = True
    return app.test_client()


def html(response):
    return response.get_data(as_text=True)


def urls(response, attribute="href"):
    return [
        unescape(value)
        for value in re.findall(fr'\b{attribute}="([^"]*)"', html(response))
    ]


def row_ids(response):
    paths = (urlsplit(url).path for url in urls(response))
    return [
        match[1]
        for path in paths
        if (match := re.fullmatch(r"/courses/([0-9a-f-]{36})", path))
    ]


def query_values(url):
    return parse_qs(urlsplit(url).query)


def test_default_catalog_and_status(client):
    status = client.get("/")
    assert status.status_code == 200 and "<dd>6</dd>" in html(status)
    response = client.get("/courses")
    assert response.status_code == 200
    assert "Найдено курсов: <strong>6</strong>" in html(response)
    assert row_ids(response) == [course["id"] for course in COURSES]


@pytest.mark.parametrize(("field", "value", "indexes"), [
    ("title", "[ВВОД].", [0, 1, 2]),
    ("description", "ТАБЛИЦ", [3, 4]),
    ("category", "АННЫ", [0, 1, 2]),
])
def test_literal_case_insensitive_filters(client, field, value, indexes):
    response = client.get("/courses", query_string={field: value})
    assert response.status_code == 200
    assert row_ids(response) == [COURSES[index]["id"] for index in indexes]


@pytest.mark.parametrize(("field", "lower", "upper"), [
    ("duration", 20, 30),
    ("difficulty", 2, 3),
    ("price", 0, 200),
])
@pytest.mark.parametrize("bounds", ["min", "max", "both"])
def test_each_numeric_range_is_inclusive(client, field, lower, upper, bounds):
    query = {}
    if bounds in ("min", "both"):
        query[f"{field}_min"] = lower
    if bounds in ("max", "both"):
        query[f"{field}_max"] = upper
    response = client.get("/courses", query_string=query)
    assert response.status_code == 200
    assert row_ids(response) == [
        course["id"]
        for course in COURSES
        if (bounds == "max" or course[field] >= lower)
        and (bounds == "min" or course[field] <= upper)
    ]


@pytest.mark.parametrize("field", ["title", "category", "duration", "difficulty", "price"])
@pytest.mark.parametrize("direction", ["asc", "desc"])
def test_single_sort(client, field, direction):
    response = client.get("/courses", query_string={"sort": f"{field}:{direction}"})
    assert response.status_code == 200
    expected = sorted(
        COURSES,
        key=lambda course: (
            course[field].lower() if isinstance(course[field], str) else course[field]
        ),
        reverse=direction == "desc",
    )
    assert row_ids(response) == [course["id"] for course in expected]


def test_all_filters_and_five_sort_criteria(client):
    query = {
        "title": "[ввод].",
        "description": "задачи",
        "category": "ные",
        "duration_min": 10,
        "duration_max": 10,
        "difficulty_min": 1,
        "difficulty_max": 1,
        "price_min": 0,
        "price_max": 90,
        "sort": ["category:asc", "duration:desc", "difficulty:asc", "price:desc", "title:desc"],
    }
    response = client.get("/courses", query_string=query)
    assert response.status_code == 200
    assert row_ids(response) == [COURSES[index]["id"] for index in (2, 0, 1)]
    assert "Найдено курсов: <strong>3</strong>" in html(response)
    query["price_max"] = 0
    free_courses = client.get("/courses", query_string=query)
    assert row_ids(free_courses) == [course["id"] for course in COURSES[:2]]
    for different_filter in (
        {"title": "бета"},
        {"description": "графы"},
        {"category": "Веб"},
        {"duration_min": 20, "duration_max": 20},
        {"difficulty_min": 2, "difficulty_max": 2},
        {"price_min": 1000, "price_max": 1000},
    ):
        empty = client.get("/courses", query_string={**query, **different_filter})
        assert "Найдено курсов: <strong>0</strong>" in html(empty)
        assert "Курсы не найдены." in html(empty)


@pytest.mark.parametrize(("query", "message"), [
    ({"duration_max": "1.5"}, "Введите целое число."),
    ({"duration_min": "0"}, "Допустимый диапазон"),
    ({"difficulty_max": "6"}, "Допустимый диапазон"),
    ({"price_min": "-1"}, "Допустимый диапазон"),
    ({"price_max": str(2**63)}, "Допустимый диапазон"),
    ({"price_min": 100, "price_max": 0}, "Верхняя граница"),
    ({"sort": "description:desc"}, "Выберите допустимые"),
    ({"sort": "title:other"}, "Выберите допустимые"),
    ({"sort": ["price:asc", "price:desc"]}, "только один раз"),
])
def test_invalid_catalog_parameters(client, query, message):
    response = client.get("/courses", query_string=query)
    assert response.status_code == 400
    assert message in html(response)
    assert "Найдено курсов" not in html(response)


def test_validation_preserves_course_form_and_refuses_write(client):
    response = client.post("/courses/new", data={
        "title": "   ",
        "description": "Есть описание",
        "category": "",
        "duration": "2.5",
        "difficulty": "9",
        "price": "-2",
    })
    assert response.status_code == 400
    assert html(response).count("Заполните это поле.") == 1
    assert "Введите целое число." in html(response)
    assert html(response).count("Допустимый диапазон") == 2
    assert "Есть описание" in html(response)
    assert 'value="2.5"' in html(response)
    assert len(row_ids(client.get("/courses"))) == len(COURSES)


def test_optional_properties_can_be_created_and_cleared(client, driver):
    with driver.session(database=DATABASE) as session:
        def find():
            return dict(session.run(
                "MATCH (c:Course {title: 'Неполный курс'}) RETURN c"
            ).single()["c"])

        assert client.post("/courses/new", data={"title": "Неполный курс"}).status_code == 303
        course = find()
        try:
            assert set(course) == {"title", "id"}
            url = f"/courses/{course['id']}"
            assert "Не указано" in html(client.get(url))
            assert "Не указана" in html(client.get("/courses"))
            edit = url + "/edit"
            filled = {"title": course["title"], "price": "0", "duration": "30",
                      "difficulty": "2", "description": "Практика", "category": "Графы"}
            assert client.post(edit, data=filled).status_code == 303
            assert find()["price"] == 0
            assert client.post(edit, data={"title": course["title"]}).status_code == 303
            assert find() == course
        finally:
            client.post(f"/courses/{course['id']}/delete")


def test_missing_values_filter_and_sort_in_neo4j(client, driver):
    blank, zero, expensive, later = [str(UUID(int=n)) for n in range(20, 24)]
    with driver.session(database=DATABASE) as session:
        session.run(
            "UNWIND $rows AS row CREATE (c:Course) SET c = row",
            rows=[
                {"id": blank, "title": "Новый 1"},
                {"id": zero, "title": "Новый 2", "price": 0, "category": "Веб"},
                {"id": expensive, "title": "Новый 3", "price": 7, "category": "Веб"},
                {"id": later, "title": "Новый 4", "price": 100},
            ],
        ).consume()
        try:
            def rows(**query):
                return row_ids(client.get("/courses", query_string={"title": "Новый", **query}))

            assert rows(price_max=0) == [zero]
            assert rows(category="веб") == [zero, expensive]
            assert rows(sort="price:asc") == [zero, expensive, later, blank]
            assert rows(sort="price:desc") == [later, expensive, zero, blank]
            assert rows(sort=["category:desc", "price:desc"]) == [expensive, zero, later, blank]
            assert rows(sort=["category:asc", "price:asc"]) == [zero, expensive, later, blank]
        finally:
            session.run(
                "MATCH (c:Course) WHERE c.id IN $ids DETACH DELETE c",
                ids=[blank, zero, expensive, later],
            ).consume()


def test_catalog_pages_keep_total_filter_and_order(client, monkeypatch):
    monkeypatch.setattr("app.repository.CATALOG_PAGE_SIZE", 2)
    query = {"title": "[ввод].", "sort": ["price:desc", "title:asc"]}
    first = client.get("/courses", query_string=query)
    second = client.get("/courses", query_string={**query, "page": 2})
    assert "Найдено курсов: <strong>3</strong>" in html(first)
    assert "Страница 2 из 2" in html(second)
    assert row_ids(first) == [COURSES[2]["id"], COURSES[0]["id"]]
    assert row_ids(second) == [COURSES[1]["id"]]
    card = next(url for url in urls(second) if urlsplit(url).path == f"/courses/{COURSES[1]['id']}")
    assert query_values(card) == {"title": ["[ввод]."], "sort": query["sort"], "page": ["2"]}
    back = next(url for url in urls(client.get(card)) if urlsplit(url).path == "/courses")
    assert query_values(back) == query_values(card)
    assert client.get("/courses?page=0").status_code == 400
    excessive = client.get("/courses", query_string={**query, "page": 8})
    assert excessive.status_code == 302 and query_values(excessive.location)["page"] == ["2"]


def test_catalog_state_in_links_and_selected_values(client):
    query = [("title", "[ввод]."), ("price_max", "000"),
             ("sort", "price:desc"), ("sort", ""), ("sort", "title:asc")]
    expected = {"title": ["[ввод]."], "price_max": ["000"],
                "sort": ["price:desc", "title:asc"]}
    catalog_url = "/courses?" + urlencode(query)
    for _ in range(2):
        response = client.get(catalog_url)
        assert response.status_code == 200
        assert 'name="title"' in html(response) and 'value="[ввод]."' in html(response)
        assert 'value="000"' in html(response)
        assert re.findall(r'<option value="([^"]+)" selected>', html(response)) == expected["sort"]

    assert any(query_values(url) == {"sort": expected["sort"]} for url in urls(response))
    course_id = row_ids(response)[0]
    for path in ("/courses/new", f"/courses/{course_id}", f"/courses/{course_id}/edit",
                 f"/courses/{course_id}/delete"):
        link = next(url for url in urls(response) if urlsplit(url).path == path)
        assert query_values(link) == expected
        view = client.get(link)
        assert view.status_code == 200
        back = next(url for url in urls(view) if urlsplit(url).path == "/courses")
        assert query_values(back) == expected
        if urls(view, "action"):
            assert query_values(urls(view, "action")[0]) == expected

    assert len(row_ids(client.get("/courses"))) == len(COURSES)
    assert 'value="title:asc" selected' in html(client.get("/courses"))


def test_status_navigation_keeps_catalog_state(client):
    query = {"title": "[ввод].", "price_max": "0", "sort": ["price:desc", "title:asc"]}
    expected = {"title": ["[ввод]."], "price_max": ["0"], "sort": query["sort"]}
    catalog = client.get("/courses", query_string=query)
    status_url = next(url for url in urls(catalog) if urlsplit(url).path == "/")
    assert query_values(status_url) == expected

    status = client.get(status_url)
    assert status.status_code == 200
    for url in urls(status):
        if urlsplit(url).path == "/courses":
            assert query_values(url) == expected
    assert any(urlsplit(url).path == "/courses" for url in urls(status))


def reset_link(response, label):
    match = re.search(rf'href="([^"]+)">{label}</a>', html(response))
    return unescape(match[1])


def test_reset_filters_and_sorting_independently(client):
    filters = {
        "title": "[ввод].", "description": "задачи", "category": "данные",
        "duration_min": "10", "duration_max": "10",
        "difficulty_min": "1", "difficulty_max": "1",
        "price_min": "0", "price_max": "90",
    }
    criteria = ["price:desc", "title:asc", "duration:desc"]
    response = client.get("/courses", query_string={**filters, "sort": criteria})
    filters_reset = reset_link(response, "Сбросить фильтры")
    sorting_reset = reset_link(response, "Сбросить сортировку")

    assert query_values(filters_reset) == {"sort": criteria}
    assert query_values(sorting_reset) == {key: [value] for key, value in filters.items()}
    unfiltered = client.get(filters_reset)
    assert len(row_ids(unfiltered)) == len(COURSES)
    assert re.findall(r'<option value="([^"]+)" selected>', html(unfiltered)) == criteria
    default_order = client.get(sorting_reset)
    assert row_ids(default_order) == [course["id"] for course in COURSES[:3]]
    assert 'value="title:asc" selected' in html(default_order)

    course_link = next(
        url for url in urls(default_order) if urlsplit(url).path == f"/courses/{COURSES[0]['id']}"
    )
    back = next(
        url for url in urls(client.get(course_link)) if urlsplit(url).path == "/courses"
    )
    assert query_values(back) == query_values(sorting_reset)


@pytest.mark.parametrize(("query", "label", "remaining"), [
    ({"price_min": "invalid", "sort": ["duration:desc", "title:asc"]},
     "Сбросить фильтры", {"sort": ["duration:desc", "title:asc"]}),
    ({"price_max": "0", "sort": "invalid:asc"},
     "Сбросить сортировку", {"price_max": ["0"]}),
])
def test_independent_reset_recovers_from_validation_error(client, query, label, remaining):
    response = client.get("/courses", query_string=query)
    assert response.status_code == 400
    url = reset_link(response, label)
    assert query_values(url) == remaining
    assert client.get(url).status_code == 200


def test_crud_preserves_uuid_and_keeps_unrelated_courses_and_relationships(client, driver):
    query = "?price_min=0&sort=price:desc&sort=title:asc"
    properties = {
        "title": "   Новый курс для проверки   ",
        "description": "Описание нового курса",
        "category": "Проверка",
        "duration": "14",
        "difficulty": "2",
        "price": "0",
    }
    title = properties["title"].strip()
    left_id, right_id = (course["id"] for course in COURSES[:2])
    with driver.session(database=DATABASE) as session:
        try:
            response = client.post("/courses/new" + query, data=properties)
            assert response.status_code == 303
            assert urlsplit(response.location).path == "/courses"
            assert query_values(response.location) == query_values(query)
            assert 'role="status">Курс добавлен.' in html(client.get(response.location))
            assert "Курс добавлен." not in html(client.get(response.location))
            record = session.run(
                "MATCH (c:Course {title: $title}) RETURN c", title=title
            ).single(strict=True)
            course = dict(record["c"])
            course_id = course["id"]
            assert UUID(course_id).version == 4
            assert course["duration"] == 14 and course["price"] == 0
            detail = f"/courses/{course_id}"
            assert title in html(client.get(detail + query))

            session.run(
                """
                MATCH (a:Course {id: $left}), (b:Course {id: $id}), (c:Course {id: $right})
                CREATE (a)-[:REQUIRES]->(b)-[:REQUIRES]->(c), (a)-[:REQUIRES]->(c)
                """,
                left=left_id,
                id=course_id,
                right=right_id,
            ).consume()

            updated = {**properties, "title": "Изменённый курс", "price": "275"}
            response = client.post(detail + "/edit" + query, data=updated)
            assert response.status_code == 303
            assert query_values(response.location) == query_values(query)
            assert 'role="status">Изменения сохранены.' in html(client.get(response.location))
            saved = session.run(
                "MATCH (c:Course {id: $id}) RETURN c", id=course_id
            ).single(strict=True)["c"]
            assert saved["title"] == updated["title"] and saved["price"] == 275
            edges = "MATCH (a)-[:REQUIRES]->(b) RETURN a.id AS source, b.id AS target"
            assert {(row["source"], row["target"]) for row in session.run(edges)} == {
                (left_id, course_id), (course_id, right_id), (left_id, right_id)
            }

            confirmation = client.get(detail + "/delete" + query)
            assert "Подтвердить удаление" in html(confirmation)
            assert client.head(detail + "/delete" + query).status_code == 200
            assert client.get(detail).status_code == 200
            response = client.post(detail + "/delete" + query)
            assert response.status_code == 303
            assert query_values(response.location) == query_values(query)
            assert 'role="status">Курс удалён.' in html(client.get(response.location))
            assert client.get(detail).status_code == 404
            assert client.post(detail + "/edit", data=updated).status_code == 404
            assert client.post(detail + "/delete").status_code == 404
            assert row_ids(client.get("/courses")) == [course["id"] for course in COURSES]
            remaining = session.run(edges).single(strict=True)
            assert (remaining["source"], remaining["target"]) == (left_id, right_id)
        finally:
            session.run(
                "MATCH (c:Course) WHERE c.title IN $titles DETACH DELETE c",
                titles=[title, "Изменённый курс"],
            ).consume()
            session.run(
                "MATCH (:Course {id: $left})-[r:REQUIRES]->(:Course {id: $right}) DELETE r",
                left=left_id,
                right=right_id,
            ).consume()


def test_unknown_uuid_and_unsafe_return_parameter(client):
    missing = client.get("/courses/not-a-uuid")
    assert missing.status_code == 404 and "Курс или страница не найдены." in html(missing)
    response = client.get("/courses/new?next=https://example.com/&title=альфа")
    action, = urls(response, "action")
    assert urlsplit(action).path == "/courses/new"
    assert query_values(action) == {"title": ["альфа"]}
    assert "example.com" not in html(response)
