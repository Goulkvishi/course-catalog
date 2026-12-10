from uuid import uuid4

from .validation import NUMBER_FIELDS, SORT_DIRECTIONS, TEXT_FIELDS

SORT_EXPRESSIONS = {
    "title": "toLower(c.title)",
    "category": "toLower(c.category)",
    "duration": "c.duration",
    "difficulty": "c.difficulty",
    "price": "c.price",
}
SUGGESTION_PAGE_SIZE = 20
CATALOG_PAGE_SIZE = 100


def list_courses(session, filters, sorting, page):
    # Имена и операторы берутся из кода, значения передаются параметрами.
    conditions = [
        f"toLower(c.{field}) CONTAINS toLower(${field})"
        for field in TEXT_FIELDS
        if field in filters
    ]
    for field in NUMBER_FIELDS:
        for bound, operator in (("min", ">="), ("max", "<=")):
            parameter = f"{field}_{bound}"
            if parameter in filters:
                conditions.append(f"c.{field} {operator} ${parameter}")

    order = []
    for field, direction in sorting:
        if field != "title":
            order.append(f"c.{field} IS NULL ASC")
        order.append(f"{SORT_EXPRESSIONS[field]} {SORT_DIRECTIONS[direction]}")
    order.append("c.id ASC")

    query = "MATCH (c:Course)"
    if conditions:
        query += "\nWHERE " + " AND ".join(conditions)
    total = session.run(query + "\nRETURN count(c) AS total", filters).single(strict=True)["total"]
    query += """
    RETURN c {.id, .title, .category, .duration, .difficulty, .price,
              .source_code, .source_institution, .source_edition} AS course
    ORDER BY """ + ", ".join(order) + "\nSKIP $offset LIMIT $limit"
    parameters = {**filters, "offset": (page - 1) * CATALOG_PAGE_SIZE, "limit": CATALOG_PAGE_SIZE}
    return [record["course"] for record in session.run(query, parameters)], total


def get_course(session, course_id):
    record = session.run(
        "MATCH (c:Course {id: $id}) RETURN c", id=str(course_id)
    ).single()
    return dict(record["c"]) if record is not None else None


def find_source_courses(session, course, codes):
    records = session.run(
        """
        MATCH (c:Course {source_institution: $institution, source_dataset: $dataset,
                         source_edition: $edition})
        WHERE c.source_code IN $codes
        WITH c.source_code AS code, collect(c {.id, .title}) AS matches
        RETURN code, CASE WHEN size(matches) = 1 THEN head(matches) END AS course
        """,
        institution=course.get("source_institution"), dataset=course.get("source_dataset"),
        edition=course.get("source_edition"), codes=list(codes),
    )
    return {record["code"]: record["course"] for record in records}


def suggest_courses(session, course_id, term, page):
    rows = session.run(
        """
        WITH toLower($term) AS term
        MATCH (c:Course)
        WHERE c.id <> $current AND
              (toLower(c.title) CONTAINS term OR
               toLower(c.category) CONTAINS term OR
               toLower(c.source_code) CONTAINS term OR
               toLower(c.id) CONTAINS term OR
               (term STARTS WITH '…' AND size(term) > 1 AND
                toLower(c.id) ENDS WITH substring(term, 1)))
        RETURN c {.id, .title, .category, .source_code, .source_institution, .source_edition} AS course
        ORDER BY toLower(c.title), c.id
        SKIP $offset LIMIT $limit
        """,
        current=str(course_id), term=term,
        offset=(page - 1) * SUGGESTION_PAGE_SIZE, limit=SUGGESTION_PAGE_SIZE + 1,
    )
    return [record["course"] for record in rows]


def create_course(session, properties):
    session.run(
        "CREATE (c:Course {id: $id}) SET c += $properties",
        id=str(uuid4()),
        properties=properties,
    ).consume()


def update_course(session, course_id, properties):
    record = session.run(
        """
        MATCH (c:Course {id: $id})
        SET c += $properties
        RETURN c.id AS id
        """,
        id=str(course_id),
        properties=properties,
    ).single()
    return record is not None


def delete_course(session, course_id):
    result = session.run(
        "MATCH (c:Course {id: $id}) DETACH DELETE c", id=str(course_id)
    )
    return result.consume().counters.nodes_deleted == 1
