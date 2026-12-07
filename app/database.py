import os

from neo4j import GraphDatabase

DATABASE = "neo4j"


def create_driver():
    uri = os.environ.get("NEO4J_URI", "bolt://127.0.0.1:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD")
    if not password:
        raise ValueError("Укажите пароль Neo4j в переменной NEO4J_PASSWORD.")

    return GraphDatabase.driver(
        uri,
        auth=(user, password),
        connection_timeout=5,
        connection_acquisition_timeout=5,
    )


def ensure_schema(driver):
    with driver.session(database=DATABASE) as session:
        session.run(
            """
            CREATE CONSTRAINT course_id_unique IF NOT EXISTS
            FOR (c:Course) REQUIRE c.id IS UNIQUE
            """
        ).consume()


def count_courses(query_runner):
    # Запрос одинаков для сессии Flask и транзакции наполнения.
    result = query_runner.run("MATCH (c:Course) RETURN count(c) AS total")
    return result.single(strict=True)["total"]
