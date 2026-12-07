import os
import re

import pytest
from neo4j import GraphDatabase

from app.database import DATABASE, ensure_schema


@pytest.fixture(scope="module")
def isolated_driver():
    password = os.environ.get("CATALOG_TEST_PASSWORD")
    project = os.environ.get("CATALOG_TEST_PROJECT")
    if not password and not project:
        pytest.skip("Требуется отдельная тестовая Neo4j.")
    allowed_project = re.fullmatch(
        r"course-catalog-stage[23]-check(?:-[a-z0-9]+)?", project or ""
    )
    if not password or not allowed_project:
        pytest.fail("Укажите пароль и уникальное имя тестового Compose-проекта.")

    # Адрес рабочего экземпляра нельзя передать через переменные приложения.
    uri = f"bolt://{project}-neo4j-1:7687"
    with GraphDatabase.driver(uri, auth=("neo4j", password)) as connection:
        with connection.session(database=DATABASE) as session:
            total = session.run("MATCH (n) RETURN count(n) AS total").single()
            if total["total"]:
                pytest.fail("Тестовая Neo4j должна быть пустой. Запись отменена.")
        ensure_schema(connection)
        yield connection
