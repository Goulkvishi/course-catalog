PATH_DISPLAY_LIMIT = 50


def _course_list(session, query, course_id):
    result = session.run(query, id=str(course_id))
    return [dict(record["course"]) for record in result]


def direct_requirements(session, course_id):
    return _course_list(
        session,
        """
        MATCH (:Course {id: $id})-[:REQUIRES]->(course:Course)
        RETURN DISTINCT course
        ORDER BY toLower(course.title), course.id
        """,
        course_id,
    )


def all_requirements(session, course_id):
    return _course_list(
        session,
        """
        MATCH (:Course {id: $id})-[:REQUIRES*1..]->(course:Course)
        RETURN DISTINCT course
        ORDER BY toLower(course.title), course.id
        """,
        course_id,
    )


def dependent_courses(session, course_id):
    return _course_list(
        session,
        """
        MATCH (:Course {id: $id})<-[:REQUIRES*1..]-(course:Course)
        RETURN DISTINCT course
        ORDER BY toLower(course.title), course.id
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


def dependency_paths(session, source_id, target_id):
    result = session.run(
        """
        MATCH path = (a:Course {id: $source_id})-[:REQUIRES*1..]->
                     (b:Course {id: $target_id})
        WHERE a <> b
        RETURN [n IN nodes(path) | n {.id, .title, .category}] AS courses,
               length(path) AS hops
        ORDER BY hops, [n IN courses | n.title], [n IN courses | n.id]
        LIMIT $limit
        """,
        source_id=str(source_id),
        target_id=str(target_id),
        limit=PATH_DISPLAY_LIMIT + 1,
    )
    return [record.data() for record in result]


def add_requirement(tx, source_id, prerequisite_id):
    parameters = {
        "source_id": str(source_id),
        "prerequisite_id": str(prerequisite_id),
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
        MERGE (a)-[:REQUIRES]->(b)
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
