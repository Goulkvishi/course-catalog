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


def successors(name):
    return f"{detail(name)}/successors"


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
    assert '<details class="course-disclosure course-id" data-internal-id>' in html(start)
    assert "<summary>Внутренний идентификатор</summary>" in html(start)
    assert f'<code>{IDS["start"]}</code>' in html(start)
    assert "Скопировать UUID" in html(start)
    assert "Требования к изучению курса" not in html(start)
    assert "Глубина – минимальное количество переходов по графу" not in html(start)
    assert links(section(start, "requirements")) == [detail("left"), detail("right")]
    assert links(section(start, "prerequisites")) == [
        detail(name) for name in ("left", "right", "merge", "middle", "foundation")
    ]
    assert "Прямых последующих курсов нет" in section(start, "successors")
    assert "У курса нет последующих курсов" in section(start, "all-successors")

    foundation = client.get(detail("foundation"))
    assert links(section(foundation, "successors")) == [detail("middle")]
    assert links(section(foundation, "all-successors")) == [
        detail(name) for name in ("middle", "left", "merge", "right", "start")
    ]
    assert "Прямых предварительных курсов нет" in section(foundation, "requirements")
    assert "У курса нет предварительных курсов" in section(foundation, "prerequisites")

    isolated = client.get(detail("isolated"))
    for name in ("requirements", "prerequisites", "successors", "all-successors"):
        assert not links(section(isolated, name))
    for name in ("requirements", "successors", "paths"):
        markup = section(start, name)
        assert 'role="combobox"' in markup
        assert IDS["left"] not in markup or name == "requirements"
        assert "<option" not in markup or name != "paths"


@pytest.mark.parametrize(("opened", "section_id", "expected"), [
    ("start", "prerequisites", [
        ("Прямые связи", ["left", "right"]),
        ("Через 1 курс", ["merge", "middle"]),
        ("Через 2 курса", ["foundation"]),
    ]),
    ("foundation", "all-successors", [
        ("Прямые связи", ["middle"]),
        ("Через 1 курс", ["left", "merge"]),
        ("Через 2 курса", ["right", "start"]),
    ]),
    ("fan_start", "prerequisites", [
        ("Прямые связи", LAYERS[0]),
        ("Через 1 курс", LAYERS[1]),
        ("Через 2 курса", LAYERS[2]),
        ("Через 3 курса", LAYERS[3]),
        ("Через 4 курса", LAYERS[4]),
        ("Через 5 курсов", LAYERS[5]),
        ("Через 6 курсов", ["fan_end"]),
    ]),
])
def test_full_lists_group_by_minimum_depth(client, opened, section_id, expected):
    markup = section(client.get(detail(opened)), section_id)
    assert "Курсы сгруппированы по кратчайшей цепочке зависимостей" in markup
    groups = re.findall(
        r'<h3 class="depth-heading panel-count">([^<]+) '
        r'<span aria-label="Количество курсов: (\d+)">\2</span>'
        r'</h3>\s*<ul[^>]*>(.*?)</ul>',
        markup,
        re.DOTALL,
    )
    assert [
        (label, int(count), links(items)) for label, count, items in groups
    ] == [
        (label, len(names), [detail(name) for name in names])
        for label, names in expected
    ]
    assert "<form" not in markup


FOUNDATION_PATHS = [
    ["foundation", "middle", "left", "start"],
    ["foundation", "middle", "merge", "left", "start"],
    ["foundation", "middle", "merge", "right", "start"],
]


@pytest.mark.parametrize(("source", "target", "expected"), [
    ("start", "left", [["left", "start"]]),
    ("left", "start", [["left", "start"]]),
    ("start", "foundation", FOUNDATION_PATHS),
    ("foundation", "start", FOUNDATION_PATHS),
    ("start", "isolated", []),
    ("left", "right", []),
    ("right", "left", []),
])
def test_path_sequences_and_direction(client, source, target, expected):
    response = client.get(detail(source), query_string={"target_id": IDS[target]})
    assert response.status_code == 200
    assert path_sequences(response) == [[detail(name) for name in path] for path in expected]
    markup = section(response, "paths")
    assert "Порядок изучения: предварительный курс → последующий курс" in markup
    assert "REQUIRES" not in markup
    if expected:
        assert 'class="chain-arrow' in markup
        assert "Есть дополнительные результаты" not in markup
        assert links("".join(re.findall(
            r'<span class="chain-course chain-current">(.*?)</span>',
            markup, re.DOTALL,
        ))) == [detail(source)] * len(expected)
        assert markup.count('class="chain-caption">Выбранный курс') == len(expected)
    else:
        assert "Цепочки зависимостей между курсами отсутствуют" in markup


@pytest.mark.parametrize(("opened", "selected"), [
    ("fan_start", "fan_end"), ("fan_end", "fan_start"),
])
def test_path_limit_and_unbounded_depth(client, opened, selected):
    response = client.get(
        detail(opened), query_string={"target_id": IDS[selected]}
    )
    paths = path_sequences(response)
    assert response.status_code == 200
    assert len({tuple(path) for path in paths}) == 50
    assert len(paths) == 50
    assert all(
        len(path) == 8 and path[0] == detail("fan_end") and path[-1] == detail("fan_start")
        for path in paths
    )
    assert "Показаны первые 50 цепочек. Есть дополнительные результаты." in html(response)


@pytest.mark.parametrize(("target", "status", "message"), [
    ("start", 400, "Выберите курс, отличный от исходного."),
    ("missing", 404, "Выбранный курс не найден."),
    ("invalid", 400, "Выберите курс из списка."),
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


@pytest.mark.parametrize("incoming", [False, True])
def test_add_and_delete_preserve_catalog_state(client, driver, incoming):
    query = "?" + urlencode(CATALOG_QUERY)
    direct_section = "successors" if incoming else "requirements"
    opposite_section = "requirements" if incoming else "successors"
    source = f"{detail('start')}/{direct_section}"
    field = "successor_id" if incoming else "prerequisite_id"
    remove = f"{source}/{IDS['isolated']}/delete"
    expected_params = query_values(query)
    before = graph_snapshot(driver)

    response = client.post(
        source + query, data={field: IDS["isolated"]}
    )
    assert response.status_code == 303
    assert urlsplit(response.location).path == detail("start")
    assert urlsplit(response.location).fragment == direct_section
    assert query_values(response.location) == expected_params
    updated = client.get(response.location)
    assert 'role="status">Зависимость добавлена.' in section(updated, direct_section)
    direct = links(section(updated, direct_section))
    new_link = next(url for url in direct if urlsplit(url).path == detail("isolated"))
    assert query_values(new_link) == expected_params
    linked = client.get(new_link)
    assert any(urlsplit(url).path == detail("start")
               for url in links(section(linked, opposite_section)))
    pending = graph_snapshot(driver)
    assert pending[0] == before[0]
    edge = (IDS["isolated"], IDS["start"]) if incoming else (IDS["start"], IDS["isolated"])
    assert edge in pending[1]

    for url in (source, remove):
        assert client.get(url + query).status_code == 405
        assert client.head(url + query).status_code == 405
    assert graph_snapshot(driver) == pending

    response = client.post(remove + query)
    assert response.status_code == 303
    assert query_values(response.location) == expected_params
    assert urlsplit(response.location).path == detail("start")
    assert urlsplit(response.location).fragment == direct_section
    deleted = client.get(response.location)
    assert 'role="status">Зависимость удалена.' in section(deleted, direct_section)
    assert graph_snapshot(driver) == before


def test_delete_cannot_remove_an_incoming_or_indirect_dependency(client, driver):
    before = graph_snapshot(driver)
    for source, target in (("left", "start"), ("start", "foundation")):
        response = client.post(f"{requirements(source)}/{IDS[target]}/delete")
        assert response.status_code == 404
        assert "Прямая зависимость не найдена" in section(response, "requirements")
    assert graph_snapshot(driver) == before


def test_dependency_kinds_follow_path_order_and_both_types_prevent_cycles(client, driver):
    assert "Обязательная" in section(client.get(detail("start")), "requirements")
    response = client.post(requirements("left"), data={
        "prerequisite_id": IDS["isolated"], "kind": "alternative",
    })
    assert response.status_code == 303
    with driver.session(database=DATABASE) as session:
        assert session.run("""
            MATCH (:Course {id: $left})-[r:REQUIRES]->(:Course {id: $other})
            RETURN r.kind AS kind
            """, left=IDS["left"], other=IDS["isolated"]).single()["kind"] == "alternative"
    assert "Альтернативная" in section(client.get(detail("left")), "requirements")
    assert "Альтернативная" in section(client.get(detail("isolated")), "successors")
    for source, target in (("start", "isolated"), ("isolated", "start")):
        response = client.get(detail(source), query_string={"target_id": IDS[target]})
        markup = section(response, "paths")
        assert path_sequences(response) == [[detail(n) for n in ("isolated", "left", "start")]]
        assert re.findall(r'chain-arrow[^"]*" title="([^"]+)"', markup) == [
            "Альтернативная", "Обязательная",
        ]
    for kind in ("mandatory", "alternative"):
        response = client.post(requirements("isolated"), data={
            "prerequisite_id": IDS["start"], "kind": kind,
        })
        assert response.status_code == 409
        assert "создаст цикл" in html(response)
    assert client.post(requirements("start"), data={
        "prerequisite_id": IDS["isolated"], "kind": "invalid",
    }).status_code == 400


def test_delete_successor_cannot_remove_an_outgoing_or_indirect_dependency(client, driver):
    before = graph_snapshot(driver)
    for opened, other in (("start", "left"), ("foundation", "start")):
        response = client.post(f"{successors(opened)}/{IDS[other]}/delete")
        assert response.status_code == 404
        assert "Прямая зависимость не найдена" in section(response, "successors")
    assert graph_snapshot(driver) == before


@pytest.mark.parametrize(("opened", "selected", "status", "message"), [
    ("start", "start", 400, "Курс не может требовать самого себя."),
    ("foundation", "middle", 409, "Такая прямая зависимость уже существует."),
    ("start", "left", 409, "Добавление этой зависимости создаст цикл."),
    ("start", "foundation", 409, "Добавление этой зависимости создаст цикл."),
    ("start", "missing", 404, "Последующий курс не найден."),
])
def test_rejected_incoming_relation_keeps_graph_unchanged(
    client, driver, opened, selected, status, message
):
    before = graph_snapshot(driver)
    response = client.post(successors(opened), data={"successor_id": IDS[selected]})
    assert response.status_code == status
    assert message in section(response, "successors")
    assert message not in section(response, "requirements")
    assert graph_snapshot(driver) == before


def test_search_form_and_path_links_keep_catalog_parameters(client):
    initial = client.get(detail("start"), query_string=CATALOG_QUERY)
    search_form = section(initial, "paths")
    hidden = re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', search_form)
    hidden = [(name, value) for name, value in hidden if name != "target_id"]
    assert query_values("?" + urlencode(hidden)) == query_values("?" + urlencode(CATALOG_QUERY))
    response = client.get(
        detail("start"), query_string=hidden + [("target_id", IDS["foundation"])]
    )
    assert response.status_code == 200
    assert f'name="target_id" value="{IDS["foundation"]}"' in section(response, "paths")
    path_links = links(section(response, "paths"))
    assert path_links
    back = next(url for url in links(html(response)) if urlsplit(url).path == "/courses")
    expected = query_values("?" + urlencode(CATALOG_QUERY))
    for url in [back, *path_links]:
        assert query_values(url) == expected


def test_suggestions_use_code_category_stable_pages_and_exclude_current(client, driver):
    endpoint = detail("start") + "/suggestions"
    with driver.session(database=DATABASE) as session:
        session.run("""
            MATCH (c:Course {id: $isolated})
            SET c.source_code = 'CS-X1', c.source_institution = 'Example University',
                c.source_edition = '2025-26'
            CREATE (:Course {id: $extra, title: 'Статистика'})
            """, isolated=IDS["isolated"], extra=IDS["missing"]).consume()
        try:
            page = client.get(endpoint).json
            assert len(page["results"]) == 20 and page["next_page"] == 2
            second = client.get(endpoint, query_string={"page": 2}).json
            assert len(second["results"]) == 1 and second["next_page"] is None
            names = [name for name in TITLES if name != "start"] + ["missing"]
            names.sort(key=lambda name: (TITLES.get(name, ("Статистика",))[0].lower(), IDS[name]))
            assert [row["id"] for row in page["results"] + second["results"]] == [
                IDS[name] for name in names
            ]
            for number, expected in ((1, page), (2, second)):
                assert client.get(endpoint, query_string={"q": "-0000-", "page": number}).json == expected
            found = client.get(endpoint, query_string={"q": "АЛГОРИТМЫ"}).json
            assert [r["id"] for r in found["results"]] == [IDS["left"], IDS["right"]]
            assert "Программирование" in found["results"][0]["label"]
            assert "Анализ данных" in found["results"][1]["label"]
            for term in ("cs-x1", "МАТЕМАТИКА"):
                result, = client.get(endpoint, query_string={"q": term}).json["results"]
                assert result["id"] == IDS["isolated"]
                assert "CS-X1 · Example University · 2025-26" in result["label"]
            assert client.get(endpoint, query_string={"q": "nothing"}).json["results"] == []
            assert client.get(endpoint, query_string={"page": "-1"}).status_code == 400
            assert client.get(endpoint, query_string={"page": "x"}).status_code == 400
        finally:
            session.run("MATCH (c:Course {id: $id}) DELETE c", id=IDS["missing"]).consume()


def test_suggestions_find_full_fragment_and_displayed_uuid(client, driver):
    endpoint = detail("start") + "/suggestions"
    page = client.get(detail("start"))
    for picker in ("requirements", "successors", "paths"):
        assert f'data-course-picker="{endpoint}"' in section(page, picker)
    target = "d2de36bb-9fef-5a08-8e23-cd36feab4793"
    with driver.session(database=DATABASE) as session:
        session.run("CREATE (:Course {id: $id, title: 'История технологий'})", id=target).consume()
        try:
            result, = client.get(endpoint, query_string={"q": target.upper()}).json["results"]
            assert result["id"] == target
            short_uuid = result["label"].split(" · ")[-1]
            assert short_uuid == "…" + target[-8:]
            for term in ("FEF-5A08-8E", target[-8:].upper(), short_uuid.upper()):
                assert client.get(endpoint, query_string={"q": term}).json == {
                    "results": [result], "next_page": None,
                }
            for term in (IDS["start"].upper(), "…", "…9fef"):
                assert client.get(endpoint, query_string={"q": term}).json["results"] == []
        finally:
            session.run("MATCH (c:Course {id: $id}) DELETE c", id=target).consume()


def test_picker_preserves_selection_on_relationship_error(client):
    response = client.post(requirements("left"), data={
        "prerequisite_id": IDS["start"], "kind": "alternative",
    })
    assert response.status_code == 409
    markup = section(response, "requirements")
    assert f'name="prerequisite_id" value="{IDS["start"]}"' in markup
    assert "Практикум · Программирование" in markup
    assert '<option value="alternative" selected>' in markup
