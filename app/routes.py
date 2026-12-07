from flask import Blueprint, current_app, render_template
from neo4j import READ_ACCESS
from neo4j.exceptions import DriverError, Neo4jError

from .database import DATABASE, count_courses

pages = Blueprint("pages", __name__)


@pages.get("/")
def home():
    driver = current_app.extensions["neo4j"]
    try:
        with driver.session(
            database=DATABASE, default_access_mode=READ_ACCESS
        ) as session:
            total = count_courses(session)
    # При исчезновении имени сервиса из Docker DNS драйвер выдаёт ValueError.
    except (DriverError, Neo4jError, ValueError):
        current_app.logger.warning("Не удалось получить количество курсов из Neo4j.")
        return render_template("index.html", total=None), 503

    return render_template("index.html", total=total)
