from contextlib import contextmanager

from flask import (
    Blueprint,
    abort,
    current_app,
    g,
    redirect,
    render_template,
    request,
    url_for,
)
from neo4j import READ_ACCESS, WRITE_ACCESS
from neo4j.exceptions import DriverError, Neo4jError

from . import repository
from .database import DATABASE, count_courses
from .validation import (
    DEFAULT_SORT,
    NUMBER_FIELDS,
    SORT_FIELDS,
    TEXT_FIELDS,
    validate_course,
    validate_filters,
    validate_sort,
)

pages = Blueprint("pages", __name__)
SORT_CHOICES = {
    f"{field}:{direction}": f"{label} · {direction_label}"
    for field, label in SORT_FIELDS.items()
    for direction, direction_label in (
        ("asc", "по возрастанию"),
        ("desc", "по убыванию"),
    )
}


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


@pages.before_request
def prepare_catalog_state():
    if request.endpoint == "pages.home":
        return

    filters, errors = validate_filters(request.args)
    sort_values = [value for value in request.args.getlist("sort") if value]
    sorting = []
    try:
        sorting = validate_sort(sort_values)
    except ValueError as error:
        errors["sort"] = str(error)

    g.catalog_errors = errors
    g.catalog_filters = filters
    g.catalog_sorting = sorting or DEFAULT_SORT
    g.sort_values = sort_values or ["title:asc"]

    if not errors:
        g.catalog_query = {key: request.args[key] for key in filters}
        if sorting:
            g.catalog_query["sort"] = sort_values
    elif request.endpoint != "pages.catalog":
        return render_template(
            "error.html", message="Исправьте параметры фильтрации и сортировки."
        ), 400


@pages.app_template_global()
def catalog_url(endpoint="pages.catalog", **values):
    return url_for(endpoint, **values, **g.get("catalog_query", {}))


@contextmanager
def course_session(access_mode=READ_ACCESS):
    driver = current_app.extensions["neo4j"]
    try:
        with driver.session(
            database=DATABASE, default_access_mode=access_mode
        ) as session:
            yield session
    # При исчезновении имени сервиса из Docker DNS возможен ValueError.
    except (DriverError, Neo4jError, ValueError):
        current_app.logger.warning("Не удалось выполнить операцию в Neo4j.")
        abort(503)


def find_course(course_id):
    with course_session() as session:
        course = repository.get_course(session, course_id)
    if course is None:
        abort(404)
    return course


@pages.get("/courses")
def catalog():
    courses = []
    if not g.catalog_errors:
        with course_session() as session:
            courses = repository.list_courses(
                session, g.catalog_filters, g.catalog_sorting
            )
    status = 400 if g.catalog_errors else 200
    return render_template(
        "catalog.html",
        courses=courses,
        errors=g.catalog_errors,
        sort_values=g.sort_values,
        text_fields=TEXT_FIELDS,
        number_fields=NUMBER_FIELDS,
        sort_choices=SORT_CHOICES,
        sort_limit=len(SORT_FIELDS),
    ), status


@pages.get("/courses/<uuid:course_id>")
def course_detail(course_id):
    return render_template("course_detail.html", course=find_course(course_id))


def render_course_form(course_id, values, errors):
    return render_template(
        "course_form.html",
        course_id=course_id,
        values=values,
        errors=errors,
        text_fields=TEXT_FIELDS,
        number_fields=NUMBER_FIELDS,
    )


@pages.route("/courses/new", defaults={"course_id": None}, methods=["GET", "POST"])
@pages.route("/courses/<uuid:course_id>/edit", methods=["GET", "POST"])
def course_form(course_id):
    if request.method != "POST":
        values = find_course(course_id) if course_id is not None else {}
        return render_course_form(course_id, values, {})

    properties, errors = validate_course(request.form)
    if errors:
        if course_id is not None:
            find_course(course_id)
        return render_course_form(course_id, request.form, errors), 400

    with course_session(WRITE_ACCESS) as session:
        if course_id is None:
            repository.create_course(session, properties)
        elif not repository.update_course(session, course_id, properties):
            abort(404)
    return redirect(catalog_url(), code=303)


@pages.route("/courses/<uuid:course_id>/delete", methods=["GET", "POST"])
def course_delete(course_id):
    if request.method != "POST":
        return render_template(
            "course_detail.html",
            course=find_course(course_id),
            confirm_delete=True,
        )

    with course_session(WRITE_ACCESS) as session:
        deleted = repository.delete_course(session, course_id)
    if not deleted:
        abort(404)
    return redirect(catalog_url(), code=303)


@pages.app_errorhandler(404)
def not_found(_error):
    return render_template(
        "error.html", message="Курс или страница не найдены."
    ), 404


@pages.errorhandler(503)
def database_unavailable(_error):
    return render_template(
        "error.html", message="База данных недоступна. Повторите попытку позже."
    ), 503
