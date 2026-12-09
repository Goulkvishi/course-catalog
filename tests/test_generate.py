from collections import defaultdict
from functools import cache

from scripts.generate import generate_courses
from scripts.seed import populate
from app.database import DATABASE


def test_synthetic_dataset_is_reproducible_sparse_and_acyclic():
    params = (1000, 7, 3, 5, .2, .15, 42)
    courses, edges, depth = generate_courses(*params)
    assert (courses, edges, depth) == generate_courses(*params)
    assert len({c["id"] for c in courses}) == len(courses) == 1000
    assert len({c["category"] for c in courses if "category" in c}) == 7
    assert len(edges) < 2000
    ids = {course["id"] for course in courses}
    assert any("price" not in course for course in courses)
    assert any(course.get("price") == 0 for course in courses)
    assert any(course.get("price", 0) > 0 for course in courses)
    assert {edge["kind"] for edge in edges} == {"mandatory", "alternative"}
    graph = defaultdict(set)
    used = set()
    for edge in edges:
        source, target = edge["course_id"], edge["prerequisite_id"]
        assert source in ids and target in ids and source != target
        assert target not in graph[source]
        graph[source].add(target)
        used.update((source, target))
    assert ids - used
    assert max(map(len, graph.values())) <= 3
    assert any(
        graph.get(left, set()) & graph.get(right, set())
        for targets in tuple(graph.values())
        for left in targets for right in targets if left != right
    )

    @cache
    def longest(node):
        return max((1 + longest(target) for target in graph.get(node, ())), default=0)

    assert {longest(node) for node in ids} == set(range(6))
    assert max(map(longest, ids)) == depth == 5


def test_synthetic_extreme_probabilities_and_depth():
    courses, edges, depth = generate_courses(4, 2, 2, 8, 1, 1, 42)
    assert all(set(course) == {"id", "title"} for course in courses)
    assert len(edges) == 4 and depth == 2
    assert {edge["kind"] for edge in edges} == {"alternative"}
    assert generate_courses(1, 1, 0, 0, 0, 0, 42)[1:] == ([], 0)


def test_bulk_loader_writes_types_and_refuses_nonempty_base(isolated_driver):
    courses, edges, _ = generate_courses(30, 2, 3, 4, .4, 1, 42)
    with isolated_driver.session(database=DATABASE) as session:
        try:
            assert session.execute_write(populate, courses, edges) == (30, len(edges))
            assert session.execute_write(populate, courses, edges) is None
            assert session.run("""
                MATCH ()-[r:REQUIRES]->() RETURN DISTINCT r.kind AS kind
                """).single()["kind"] == "alternative"
        finally:
            session.run(
                "MATCH (c:Course) WHERE c.id IN $ids DETACH DELETE c",
                ids=[course["id"] for course in courses],
            ).consume()
