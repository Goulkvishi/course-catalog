from neo4j.exceptions import DriverError, Neo4jError

from app.database import DATABASE, count_courses, create_driver, ensure_schema
from scripts.seed_data import build_seed_data


def populate(tx, courses, dependencies):
    # Проверка пустой базы и обе записи входят в одну транзакцию.
    if count_courses(tx):
        return None

    nodes = tx.run(
        "UNWIND $courses AS properties CREATE (c:Course) SET c = properties",
        courses=courses,
    ).consume().counters.nodes_created

    relationships = tx.run(
        """
        UNWIND $dependencies AS dependency
        MATCH (c:Course {id: dependency.course_id})
        MATCH (p:Course {id: dependency.prerequisite_id})
        MERGE (c)-[r:REQUIRES]->(p)
        SET r.kind = 'mandatory'
        """,
        dependencies=dependencies,
    ).consume().counters.relationships_created
    return nodes, relationships


def main():
    courses, dependencies = build_seed_data()
    try:
        with create_driver() as driver:
            ensure_schema(driver)
            with driver.session(database=DATABASE) as session:
                counts = session.execute_write(populate, courses, dependencies)
    except (DriverError, Neo4jError, ValueError):
        raise SystemExit(
            "Не удалось наполнить Neo4j. Проверьте подключение и схему базы."
        ) from None

    if counts is None:
        print("В базе уже есть курсы. Наполнение пропущено.")
        return

    nodes, relationships = counts
    print(f"Создано курсов: {nodes}. Создано связей REQUIRES: {relationships}.")


if __name__ == "__main__":
    main()
