from uuid import uuid4

from .validation import NUMBER_FIELDS, SORT_DIRECTIONS, TEXT_FIELDS

SORT_EXPRESSIONS = {
    "title": "toLower(c.title)",
    "category": "toLower(c.category)",
    "duration": "c.duration",
    "difficulty": "c.difficulty",
    "price": "c.price",
}


def list_courses(session, filters, sorting):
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
    query += "\nRETURN c\nORDER BY " + ", ".join(order)
    return [dict(record["c"]) for record in session.run(query, filters)]


def get_course(session, course_id):
    record = session.run(
        "MATCH (c:Course {id: $id}) RETURN c", id=str(course_id)
    ).single()
    return dict(record["c"]) if record is not None else None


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
