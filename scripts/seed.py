from neo4j.exceptions import DriverError, Neo4jError

from app.database import DATABASE, create_driver, ensure_schema
from scripts.seed_data import build_seed_data


BATCH_SIZE = 1000


def populate(tx, courses, dependencies):
    # Батчи передаются по отдельности, но подтверждаются вместе.
    if tx.run("MATCH (n) RETURN 1 LIMIT 1").single() is not None:
        return None
    nodes = relationships = 0
    for offset in range(0, len(courses), BATCH_SIZE):
        nodes += tx.run(
            "UNWIND $courses AS properties CREATE (c:Course) SET c = properties",
            courses=courses[offset:offset + BATCH_SIZE],
        ).consume().counters.nodes_created
    for offset in range(0, len(dependencies), BATCH_SIZE):
        relationships += tx.run(
            """
            UNWIND $dependencies AS dependency
            MATCH (c:Course {id: dependency.course_id})
            MATCH (p:Course {id: dependency.prerequisite_id})
            MERGE (c)-[r:REQUIRES]->(p)
            SET r.kind = coalesce(dependency.kind, 'mandatory'), r.groups = dependency.groups
            """,
            dependencies=dependencies[offset:offset + BATCH_SIZE],
        ).consume().counters.relationships_created
    if (nodes, relationships) != (len(courses), len(dependencies)):
        raise ValueError("Количество записанных узлов или связей не совпало с набором.")
    return nodes, relationships


def load_courses(courses, dependencies):
    with create_driver() as driver:
        ensure_schema(driver)
        with driver.session(database=DATABASE) as session:
            return session.execute_write(populate, courses, dependencies)


def main():
    courses, dependencies = build_seed_data()
    try:
        counts = load_courses(courses, dependencies)
    except (DriverError, Neo4jError, ValueError):
        raise SystemExit(
            "Не удалось наполнить Neo4j. Проверьте подключение и схему базы."
        ) from None

    if counts is None:
        print("В базе уже есть данные. Наполнение пропущено.")
        return

    nodes, relationships = counts
    print(f"Создано курсов: {nodes}. Создано связей REQUIRES: {relationships}.")


if __name__ == "__main__":
    main()
