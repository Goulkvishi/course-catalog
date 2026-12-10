import csv
import json
import re

import pytest

from app import create_app
from app.database import DATABASE
from scripts.dataset_adapters.curriculum_corpus import COURSE_FIELDS, EDGE_FIELDS, SCOPE_FIELDS
from scripts.import_dataset import main, prepare_import
from scripts.seed import populate


@pytest.fixture
def corpus(tmp_path):
    scope = {"institution": "Example University", "dataset": "example@2025-26", "edition": "2025-26"}
    courses = [
        {"code": code, "title": f"Course {code}", "subject": "CS",
         "prereq_operator_stated": "True"}
        for code in "ABCDEFHQR"
    ]
    courses[3].update(
        description="Euclid&#x27;s &amp; &lt;script&gt;danger()&lt;/script&gt;",
        prerequisites_raw="A and (B or C) and (E or F)",
    )
    courses[-1].update(prerequisites_raw="Course A is recommended. &lt;img src=x&gt;")
    courses += [dict(courses[4]), {"code": "H", "title": "Another course"},
                {"code": "Z", "title_ar": "مقدمة"}, {"code": "BAD", "title": ""}]
    another_edition = {**scope, "dataset": "example@2024-25", "edition": "2024-25"}
    courses += [{**another_edition, "code": "D", "title": "Previous D"},
                {**another_edition, "code": "MISSING", "title": "Unrelated edition"}]
    with (tmp_path / "courses.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[*SCOPE_FIELDS, *sorted(COURSE_FIELDS), "credits"])
        writer.writeheader()
        writer.writerows({**scope, **row} for row in courses)
    entries = [
        ("D", "A", 0, 0), ("D", "A", 0, 0),
        ("D", "B", 1, 1), ("D", "C", 1, 1),
        ("D", "E", 2, 1), ("D", "F", 2, 1),
        ("B", "D", 0, 0), ("A", "A", 0, 0), ("C", "MISSING", 0, 0),
        ("E", "H", 0, 0), ("Q", "F", 0, 0), ("R", "A", 0, 0),
    ]
    with (tmp_path / "prereq_edges.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[*SCOPE_FIELDS, *sorted(EDGE_FIELDS)])
        writer.writeheader()
        writer.writerows({
            **scope, "target_course": current, "source_prereq": prerequisite,
            "group_index": group, "is_alternative": alternative,
            "timing": "concurrent" if current == "Q" else "before",
            "min_grade": "C" if current == "D" and prerequisite == "A" else "",
        } for current, prerequisite, group, alternative in reversed(entries))
    return tmp_path


def test_real_schema_transform_preserves_independent_groups_and_reports_exclusions(corpus):
    courses, edges, report = prepare_import(corpus)
    by_id = {course["id"]: course for course in courses}
    definitions = {(by_id[e["course_id"]]["source_code"], by_id[e["prerequisite_id"]]["source_code"]):
                   (e["kind"], e["groups"]) for e in edges}
    assert definitions == {
        ("D", "A"): ("mandatory", [0]), ("B", "D"): ("mandatory", [0]),
        ("D", "C"): ("alternative", [1]), ("D", "E"): ("alternative", [2]),
        ("D", "F"): ("alternative", [2]),
    }
    assert report["maximum_depth"] == 2 and report["cycles_detected"] == 1
    expected_reasons = {
        "duplicate_course", "invalid_course", "duplicate_requirement", "self_reference",
        "missing_reference", "ambiguous_reference", "non_prior_requirement", "recommendation", "cycle",
    }
    assert {reason for reason, count in report["exclusion_counts"].items() if count} == expected_reasons
    assert max(report["exclusion_counts"].values()) == 1
    assert all(issue["source_id"] for issue in report["exclusions"])
    assert len({c["id"] for c in courses if c["source_code"] == "D"}) == 2
    assert len({c["id"] for c in courses if c["source_code"] == "H"}) == 2
    assert all("price" not in course and "duration" not in course for course in courses)
    example = next(c for c in courses if "source_prerequisite_logic" in c and c["source_code"] == "D")
    logic = json.loads(example["source_prerequisite_logic"])
    assert [[item["code"] for item in group["options"]] for group in logic] == [["A"], ["B", "C"], ["E", "F"]]
    assert logic[0]["options"][0]["min_grade"] == "C"
    assert example["source_prerequisites"] == "A and (B or C) and (E or F)"
    assert (courses, edges, report) == prepare_import(corpus)


def test_scope_and_dry_run_never_connect_to_neo4j(corpus, monkeypatch):
    def forbidden(*args):
        raise AssertionError("Dry run called the writer")

    monkeypatch.setattr("scripts.import_dataset.load_courses", forbidden)
    report_file = corpus / "result.json"
    main([str(corpus), "--institution", "example", "--edition", "2025-26",
          "--limit", "3", "--dry-run", "--report", str(report_file)])
    normal = prepare_import(corpus, "Example University", "2025-26", 3)
    assert normal == prepare_import(corpus, "Example University", "2025-26", 3)
    report = json.loads(report_file.read_text(encoding="utf-8"))
    assert report["status"] == "dry_run" and report["loaded_courses"] == 0
    assert report["selected_courses"] == 3
    assert report["exclusion_counts"]["outside_subgraph"] > 0
    assert report["mandatory_relationships"] + report["alternative_relationships"] >= 2


def test_imported_groups_and_source_survive_manual_change(corpus, isolated_driver):
    courses, edges, _ = prepare_import(corpus)
    by_code = {c["source_code"]: c for c in courses if c["source_edition"] == "2025-26"}
    current, predecessor = by_code["D"], by_code["C"]
    with isolated_driver.session(database=DATABASE) as session:
        try:
            assert session.execute_write(populate, courses, edges) == (len(courses), len(edges))
            stored = session.run(
                """MATCH (:Course {id: $id})-[r:REQUIRES]->(p:Course)
                   RETURN p.source_code AS code, r.kind AS kind, r.groups AS groups
                   ORDER BY code""", id=current["id"],
            ).data()
            assert stored == [
                {"code": "A", "kind": "mandatory", "groups": [0]},
                {"code": "C", "kind": "alternative", "groups": [1]},
                {"code": "E", "kind": "alternative", "groups": [2]},
                {"code": "F", "kind": "alternative", "groups": [2]},
            ]
            client = create_app(isolated_driver).test_client()
            url = f"/courses/{current['id']}"
            page = client.get(url, query_string={"category": "CS"}).get_data(as_text=True)
            card = requirements_panel(page)
            assert "Требования к изучению курса" in card
            assert "Необходимо выполнить каждое из следующих требований" in card
            assert card.count("Необходимо пройти хотя бы один из следующих курсов") == 2
            assert "<strong>Необходимо пройти</strong>" in card
            assert "Минимальная оценка C" in card
            assert f'/courses/{by_code["A"]["id"]}?category=CS">A · Course A</a>' in card
            assert f'/courses/{by_code["B"]["id"]}?category=CS">B · Course B</a>' in card
            assert card.count("Нет прямой связи в графе") == 1
            assert 'class="course-disclosure">\n        <summary>Оригинальный текст требования</summary>' in card
            assert "A and (B or C) and (E or F)" in card
            assert "<dt>Код курса</dt><dd>D</dd>" in page
            assert "<dt>Университет</dt><dd>Example University</dd>" in page
            assert "<dt>Редакция каталога</dt><dd>2025-26</dd>" in page
            assert "Euclid&#39;s &amp; &lt;script&gt;danger()&lt;/script&gt;" in page
            assert "Euclid&amp;#x27;s" not in page and "<script>danger()" not in page

            def panel(code):
                return requirements_panel(client.get(f"/courses/{by_code[code]['id']}").get_data(as_text=True))

            missing = panel("C")
            assert "Курс не найден в каталоге" in missing and "MISSING" in missing
            assert "<a " not in missing and "Unrelated edition" not in missing
            assert "Несколько курсов с этим кодом" in panel("E") and "<a " not in panel("E")
            assert "Совместное прохождение" in panel("Q")
            fallback = panel("R")
            assert '<details class="course-disclosure" open>' in fallback
            assert "Course A is recommended. &lt;img src=x&gt;" in fallback
            assert "<img" not in fallback and "Необходимо" not in fallback

            assert client.post(f"{url}/requirements/{predecessor['id']}/delete").status_code == 303
            saved = session.run("MATCH (c:Course {id: $id}) RETURN c", id=current["id"]).single()["c"]
            assert saved["source_prerequisite_logic"] == current["source_prerequisite_logic"]
            assert saved["description"] == current["description"]
            updated = panel("D")
            assert "Оригинальные требования университета. Изменения связей в приложении не изменяют эти сведения" in updated
            assert f'/courses/{predecessor["id"]}">C · Course C</a>' in updated
            assert updated.count("Нет прямой связи в графе") == 2
        finally:
            session.run("MATCH (c:Course) WHERE c.id IN $ids DETACH DELETE c",
                        ids=[course["id"] for course in courses]).consume()


def requirements_panel(page):
    return re.search(r'<section [^>]+aria-labelledby="source-requirements-title">(.*?)</section>',
                     page, re.DOTALL)[1]
