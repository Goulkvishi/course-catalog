from uuid import UUID

from scripts.seed_data import build_seed_data


def test_seed_courses_follow_model():
    courses, _ = build_seed_data()
    ids = {course["id"] for course in courses}

    assert len(courses) == len(ids) == 40
    assert all(str(UUID(course_id)) == course_id for course_id in ids)
    assert len({course["category"] for course in courses}) == 6
    assert {course["difficulty"] for course in courses} == {1, 2, 3, 4, 5}
    assert min(course["price"] for course in courses) == 0

    for course in courses:
        for field in ("title", "description", "category"):
            assert course[field] and course[field] == course[field].strip()
        for field in ("duration", "difficulty", "price"):
            assert type(course[field]) is int
        assert course["duration"] > 0

    assert build_seed_data()[0] == courses


def test_seed_dependencies_are_unique_and_point_to_earlier_courses():
    courses, dependencies = build_seed_data()
    order = {course["id"]: index for index, course in enumerate(courses)}
    edges = {
        (dependency["course_id"], dependency["prerequisite_id"])
        for dependency in dependencies
    }

    assert 50 <= len(dependencies) <= 70
    assert len(edges) == len(dependencies)
    assert all(
        order[course] > order[prerequisite] for course, prerequisite in edges
    )
