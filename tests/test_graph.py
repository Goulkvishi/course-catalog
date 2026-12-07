import re
from html import unescape
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID

import pytest

from app import create_app
from app.database import DATABASE

GRAPH_COURSES = {
    "start": ("Практикум", "Программирование"),
    "left": ("Алгоритмы", "Программирование"),
    "right": ("алгоритмы", "Анализ данных"),
    "merge": ("Графы", "Базы данных"),
    "middle": ("Структуры данных", "Программирование"),
    "foundation": ("Основы Python", "Программирование"),
    "isolated": ("Статистика", "Математика"),
    "fan_start": ("Курс с разветвлениями", "Графы"),
    "fan_end": ("Основа курса с разветвлениями", "Графы"),
}
BASE_EDGES = [
    ("start", "right"),
    ("start", "left"),
    ("left", "merge"),
    ("right", "merge"),
    ("left", "middle"),
    ("merge", "middle"),
    ("middle", "foundation"),
]

# Два узла на каждом из шести уровней дают 64 пути по семь переходов.
LAYERS = [[f"layer_{index}_a", f"layer_{index}_b"] for index in range(6)]
FAN_LEVELS = [["fan_start"], *LAYERS, ["fan_end"]]
FAN_EDGES = [
    (source, target)
    for level, next_level in zip(FAN_LEVELS, FAN_LEVELS[1:])
    for source in level
    for target in next_level
]
TITLES = GRAPH_COURSES | {
    course: (f"Уровень {i + 1}, вариант {variant}", "Графы")
    for i, layer in enumerate(LAYERS)
    for variant, course in enumerate(layer, start=1)
}
IDS = {name: str(UUID(int=index)) for index, name in enumerate(TITLES, start=101)}
IDS["missing"] = str(UUID(int=999))
CATALOG_QUERY = [
    ("category", "Программирование"),
    ("price_max", "0"),
    ("sort", "duration:desc"),
    ("sort", "title:asc"),
]


@pytest.fixture
def driver(isolated_driver):
    courses = [
        {
            "id": IDS[name],
            "title": title,
            "description": "Интеграционный тест графа.",
            "category": category,
            "duration": 8,
            "difficulty": 1,
            "price": 0,
        }
        for name, (title, category) in TITLES.items()
    ]
    edges = [
        [IDS[source], IDS[target]] for source, target in BASE_EDGES + FAN_EDGES
    ]
    try:
        with isolated_driver.session(database=DATABASE) as session:
            session.run(
                "UNWIND $rows AS row CREATE (c:Course) SET c = row",
                rows=courses,
            ).consume()
            session.run(
                """
                UNWIND $edges AS edge
                MATCH (a:Course {id: edge[0]}), (b:Course {id: edge[1]})
                CREATE (a)-[:REQUIRES]->(b)
                """,
                edges=edges,
            ).consume()
        yield isolated_driver
    finally:
        with isolated_driver.session(database=DATABASE) as session:
            session.run(
                "MATCH (c:Course) WHERE c.id IN $ids DETACH DELETE c",
                ids=[course["id"] for course in courses],
            ).consume()


@pytest.fixture
def client(driver):
    app = create_app(driver)
    app.testing = True
    return app.test_client()


def detail(name):
    return f"/courses/{IDS[name]}"


def requirements(name):
    return f"{detail(name)}/requirements"


def html(response):
    return response.get_data(as_text=True)


def section(response, name):
    return re.search(
        rf'<section id="{name}"[^>]*>(.*?)</section>', html(response), re.DOTALL
    )[1]


def links(markup):
    return [unescape(url) for url in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', markup)]


def path_sequences(response):
    return [
        [urlsplit(url).path for url in links(row)]
        for row in re.findall(r"<li>(.*?)</li>", section(response, "paths"), re.DOTALL)
    ]


def query_values(url):
    return parse_qs(urlsplit(url).query)


def graph_snapshot(driver):
    with driver.session(database=DATABASE) as session:
        courses = session.run("MATCH (c:Course) RETURN count(c) AS count").single()
        edges = session.run(
            """
            MATCH (a:Course)-[:REQUIRES]->(b:Course)
            RETURN a.id AS source, b.id AS target ORDER BY source, target
            """
        )
        return courses["count"], [(row["source"], row["target"]) for row in edges]


def test_direct_transitive_and_reverse_lists(client):
    start = client.get(detail("start"))
    assert start.status_code == 200
    assert links(section(start, "requirements")) == [detail("left"), detail("right")]
    assert links(section(start, "prerequisites")) == [
        detail(name) for name in ("left", "right", "merge", "foundation", "middle")
    ]
    assert "Другие курсы не зависят" in section(start, "dependents")

    foundation = client.get(detail("foundation"))
    assert links(section(foundation, "dependents")) == [
        detail(name) for name in ("left", "right", "merge", "start", "middle")
    ]
    assert "Прямых предварительных курсов нет" in section(foundation, "requirements")
    assert "У курса нет предварительных курсов" in section(foundation, "prerequisites")

    isolated = client.get(detail("isolated"))
    for name in ("requirements", "prerequisites", "dependents"):
        assert not links(section(isolated, name))
    for name in ("requirements", "paths"):
        markup = section(start, name)
        assert f'<option value="{IDS["start"]}"' not in markup
        assert f"Алгоритмы – Программирование ({IDS['left']})" in markup
        assert f"алгоритмы – Анализ данных ({IDS['right']})" in markup


@pytest.mark.parametrize(("source", "target", "expected"), [
    ("start", "left", [["start", "left"]]),
    ("start", "foundation", [
        ["start", "left", "middle", "foundation"],
        ["start", "left", "merge", "middle", "foundation"],
        ["start", "right", "merge", "middle", "foundation"],
    ]),
    ("foundation", "start", []),
    ("start", "isolated", []),
])
def test_path_sequences_and_direction(client, source, target, expected):
    response = client.get(detail(source), query_string={"target_id": IDS[target]})
    assert response.status_code == 200
    assert path_sequences(response) == [[detail(name) for name in path] for path in expected]
    if expected:
        assert " → " in section(response, "paths")
        assert "Есть дополнительные результаты" not in section(response, "paths")
    else:
        assert "Направленных цепочек до выбранного курса нет" in section(response, "paths")


def test_path_limit_and_unbounded_depth(client):
    response = client.get(
        detail("fan_start"), query_string={"target_id": IDS["fan_end"]}
    )
    paths = path_sequences(response)
    assert response.status_code == 200
    assert len({tuple(path) for path in paths}) == 50
    assert len(paths) == 50
    assert all(
        len(path) == 8 and path[0] == detail("fan_start") and path[-1] == detail("fan_end")
        for path in paths
    )
    assert "Показаны первые 50 цепочек. Есть дополнительные результаты." in html(response)


@pytest.mark.parametrize(("target", "status", "message"), [
    ("start", 400, "Выберите курс, отличный от исходного."),
    ("missing", 404, "Целевой курс не найден."),
    ("invalid", 400, "Выберите целевой курс из списка."),
])
def test_path_rejects_invalid_target(client, target, status, message):
    response = client.get(
        detail("start"), query_string={"target_id": IDS.get(target, "")}
    )
    assert response.status_code == status
    assert message in section(response, "paths")


@pytest.mark.parametrize(("source", "target", "status", "message"), [
    ("start", "start", 400, "Курс не может требовать самого себя."),
    ("start", "left", 409, "Такая прямая зависимость уже существует."),
    ("left", "start", 409, "Добавление этой зависимости создаст цикл."),
    ("foundation", "start", 409, "Добавление этой зависимости создаст цикл."),
    ("fan_end", "fan_start", 409, "Добавление этой зависимости создаст цикл."),
    ("start", "missing", 404, "Предварительный курс не найден."),
    ("missing", "start", 404, "Курс или страница не найдены."),
    ("start", "invalid", 400, "Выберите предварительный курс из списка."),
])
def test_rejected_dependency_leaves_graph_unchanged(
    client, driver, source, target, status, message
):
    before = graph_snapshot(driver)
    response = client.post(
        requirements(source), data={"prerequisite_id": IDS.get(target, "broken")}
    )
    assert response.status_code == status
    assert message in html(response)
    assert graph_snapshot(driver) == before


def test_add_and_delete_preserve_catalog_state(client, driver):
    query = "?" + urlencode(CATALOG_QUERY)
    source = requirements("start")
    remove = f"{source}/{IDS['isolated']}/delete"
    expected_params = query_values(query)
    before = graph_snapshot(driver)

    response = client.post(
        source + query, data={"prerequisite_id": IDS["isolated"]}
    )
    assert response.status_code == 303
    assert urlsplit(response.location).path == detail("start")
    assert query_values(response.location) == expected_params
    updated = client.get(response.location)
    assert 'role="status">Зависимость добавлена.' in section(updated, "requirements")
    direct = links(section(updated, "requirements"))
    new_link = next(url for url in direct if urlsplit(url).path == detail("isolated"))
    assert query_values(new_link) == expected_params
    linked = client.get(new_link)
    assert any(urlsplit(url).path == detail("start")
               for url in links(section(linked, "dependents")))
    pending = graph_snapshot(driver)
    assert pending[0] == before[0]
    assert (IDS["start"], IDS["isolated"]) in pending[1]

    for url in (source, remove):
        assert client.get(url + query).status_code == 405
        assert client.head(url + query).status_code == 405
    assert graph_snapshot(driver) == pending

    response = client.post(remove + query)
    assert response.status_code == 303
    assert query_values(response.location) == expected_params
    assert urlsplit(response.location).path == detail("start")
    deleted = client.get(response.location)
    assert 'role="status">Зависимость удалена.' in section(deleted, "requirements")
    assert graph_snapshot(driver) == before


def test_delete_cannot_remove_an_incoming_or_indirect_dependency(client, driver):
    before = graph_snapshot(driver)
    for source, target in (("left", "start"), ("start", "foundation")):
        response = client.post(f"{requirements(source)}/{IDS[target]}/delete")
        assert response.status_code == 404
        assert "Прямая зависимость не найдена" in section(response, "requirements")
    assert graph_snapshot(driver) == before


def test_search_form_and_path_links_keep_catalog_parameters(client):
    initial = client.get(detail("start"), query_string=CATALOG_QUERY)
    search_form = section(initial, "paths")
    hidden = re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', search_form)
    assert query_values("?" + urlencode(hidden)) == query_values("?" + urlencode(CATALOG_QUERY))
    response = client.get(
        detail("start"), query_string=hidden + [("target_id", IDS["foundation"])]
    )
    assert response.status_code == 200
    assert f'<option value="{IDS["foundation"]}" selected>' in section(response, "paths")
    path_links = links(section(response, "paths"))
    assert path_links
    back = next(url for url in links(html(response)) if urlsplit(url).path == "/courses")
    expected = query_values("?" + urlencode(CATALOG_QUERY))
    for url in [back, *path_links]:
        assert query_values(url) == expected
