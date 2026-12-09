from neo4j import Query, unit_of_work

PATH_DISPLAY_LIMIT = 50
GRAPH_QUERY_TIMEOUT = 8


def _course_list(session, query, course_id):
    result = session.run(Query(query, timeout=GRAPH_QUERY_TIMEOUT), id=str(course_id))
    return [dict(record["course"]) for record in result]


def direct_requirements(session, course_id):
    return _course_list(
        session,
        """
        MATCH (:Course {id: $id})-[r:REQUIRES]->(c:Course)
        RETURN c {.id, .title, .category, kind: coalesce(r.kind, 'mandatory'),
                  .source_code, .source_institution, .source_edition, groups: r.groups} AS course
        ORDER BY toLower(course.title), course.id
        """,
        course_id,
    )


def all_requirements(session, course_id):
    return _course_list(
        session,
        """
        MATCH path = (:Course {id: $id})-[:REQUIRES*1..]->(course:Course)
        WITH course, min(length(path)) AS depth
        RETURN course {.id, .title, .category, depth: depth} AS course
        ORDER BY course.depth, toLower(course.title), course.id
        """,
        course_id,
    )


def direct_successors(session, course_id):
    return _course_list(
        session,
        """
        MATCH (:Course {id: $id})<-[r:REQUIRES]-(c:Course)
        RETURN c {.id, .title, .category, kind: coalesce(r.kind, 'mandatory'),
                  .source_code, .source_institution, .source_edition, groups: r.groups} AS course
        ORDER BY toLower(course.title), course.id
        """,
        course_id,
    )


def all_successors(session, course_id):
    return _course_list(
        session,
        """
        MATCH path = (:Course {id: $id})<-[:REQUIRES*1..]-(course:Course)
        WITH course, min(length(path)) AS depth
        RETURN course {.id, .title, .category, depth: depth} AS course
        ORDER BY course.depth, toLower(course.title), course.id
        """,
        course_id,
    )


def other_courses(session, course_id):
    return _course_list(
        session,
        """
        MATCH (course:Course)
        WHERE course.id <> $id
        RETURN course {.id, .title, .category} AS course
        ORDER BY toLower(course.title), course.id
        """,
        course_id,
    )


def dependency_paths(session, course_id, selected_id):
    result = session.run(
        Query("""
        MATCH (current:Course {id: $course_id}),
              (selected:Course {id: $selected_id})
        WHERE current <> selected
        CALL (current, selected) {
            MATCH path = (current)-[:REQUIRES*1..]->(selected)
            RETURN path
            UNION ALL
            MATCH path = (selected)-[:REQUIRES*1..]->(current)
            RETURN path
        }
        RETURN [n IN reverse(nodes(path)) | n {.id, .title, .category}] AS courses,
               [r IN reverse(relationships(path)) | coalesce(r.kind, 'mandatory')] AS kinds,
               length(path) AS hops
        ORDER BY hops, [n IN courses | n.title], [n IN courses | n.id]
        LIMIT $limit
        """, timeout=GRAPH_QUERY_TIMEOUT),
        course_id=str(course_id),
        selected_id=str(selected_id),
        limit=PATH_DISPLAY_LIMIT + 1,
    )
    return [record.data() for record in result]


@unit_of_work(timeout=GRAPH_QUERY_TIMEOUT)
def add_requirement(tx, source_id, prerequisite_id, kind):
    parameters = {
        "source_id": str(source_id),
        "prerequisite_id": str(prerequisite_id),
        "kind": kind,
    }
    # Обратный путь от b к a замкнётся в цикл после добавления a -> b.
    check = tx.run(
        """
        MATCH (a:Course {id: $source_id}), (b:Course {id: $prerequisite_id})
        RETURN CASE
            WHEN a = b THEN 'self'
            WHEN EXISTS { MATCH (a)-[:REQUIRES]->(b) } THEN 'duplicate'
            WHEN EXISTS { MATCH (b)-[:REQUIRES*1..]->(a) } THEN 'cycle'
            ELSE 'allowed'
        END AS status
        """,
        parameters,
    ).single()
    if check is None:
        return "missing"
    if check["status"] != "allowed":
        return check["status"]

    tx.run(
        """
        MATCH (a:Course {id: $source_id}), (b:Course {id: $prerequisite_id})
        CREATE (a)-[:REQUIRES {kind: $kind}]->(b)
        """,
        parameters,
    ).consume()
    return "added"


def delete_requirement(session, source_id, prerequisite_id):
    result = session.run(
        """
        MATCH (:Course {id: $source_id})-[r:REQUIRES]->
              (:Course {id: $prerequisite_id})
        DELETE r
        """,
        source_id=str(source_id),
        prerequisite_id=str(prerequisite_id),
    )
    return result.consume().counters.relationships_deleted > 0
