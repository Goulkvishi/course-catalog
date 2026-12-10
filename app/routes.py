from contextlib import contextmanager
from html import unescape
from itertools import groupby
from uuid import UUID

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from neo4j import READ_ACCESS, WRITE_ACCESS
from neo4j.exceptions import DriverError, Neo4jError

from . import graph, repository
from .database import DATABASE, count_courses
from .source_requirements import TIMINGS, readable_requirements
from .validation import (
    DEFAULT_SORT,
    MAX_INTEGER,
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
REQUIREMENT_ERRORS = {
    "self": ("Курс не может требовать самого себя.", 400),
    "duplicate": ("Такая прямая зависимость уже существует.", 409),
    "cycle": ("Добавление этой зависимости создаст цикл.", 409),
}
REQUIREMENT_KINDS = {"mandatory": "Обязательная", "alternative": "Альтернативная"}
GRAPH_TIMEOUT_MESSAGE = "Запрос к графу занял слишком много времени. Результат не получен."


@pages.get("/")
def home():
    with course_session() as session:
        total = count_courses(session)
    return render_template("index.html", total=total)


@pages.before_request
def prepare_catalog_state():
    if request.endpoint == "pages.course_suggestions" or (
        request.endpoint == "pages.home" and not request.args
    ):
        return

    filters, errors = validate_filters(request.args)
    sort_values = [value for value in request.args.getlist("sort") if value]
    g.catalog_filter_query = {
        key: request.args[key] for key in dict.fromkeys((*filters, *errors))
    }
    g.catalog_sort_query = {"sort": sort_values} if sort_values else {}
    sorting = []
    try:
        sorting = validate_sort(sort_values)
    except ValueError as error:
        errors["sort"] = str(error)

    g.catalog_errors = errors
    g.catalog_filters = filters
    g.catalog_sorting = sorting or DEFAULT_SORT
    g.sort_values = sort_values or ["title:asc"]
    g.catalog_page = requested_page(repository.CATALOG_PAGE_SIZE)
    if g.catalog_page is None:
        errors["page"] = "Недопустимый номер страницы."

    if not errors:
        g.catalog_query = {**g.catalog_filter_query, **g.catalog_sort_query}
        if g.catalog_page > 1:
            g.catalog_query["page"] = g.catalog_page
    elif request.endpoint not in ("pages.catalog", "pages.home"):
        return render_template(
            "error.html", message="Исправьте параметры фильтрации и сортировки."
        ), 400


@pages.app_template_global()
def catalog_url(endpoint="pages.catalog", **values):
    return url_for(endpoint, **{**g.get("catalog_query", {}), **values})


@contextmanager
def course_session(access_mode=READ_ACCESS):
    driver = current_app.extensions["neo4j"]
    try:
        with driver.session(
            database=DATABASE, default_access_mode=access_mode
        ) as session:
            yield session
    # При исчезновении имени сервиса из Docker DNS возможен ValueError.
    except Neo4jError as error:
        if "TimedOut" in (error.code or ""):
            abort(503, description=GRAPH_TIMEOUT_MESSAGE)
        current_app.logger.warning("Не удалось выполнить операцию в Neo4j.")
        abort(503)
    except (DriverError, ValueError):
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
    total = last_page = 0
    if not g.catalog_errors:
        with course_session() as session:
            courses, total = repository.list_courses(
                session, g.catalog_filters, g.catalog_sorting, g.catalog_page
            )
        size = repository.CATALOG_PAGE_SIZE
        last_page = max(1, (total + size - 1) // size)
        if g.catalog_page > last_page:
            return redirect(catalog_url(page=last_page if last_page > 1 else None))
    status = 400 if g.catalog_errors else 200
    return render_template(
        "catalog.html",
        courses=courses,
        total=total,
        last_page=last_page,
        errors=g.catalog_errors,
        sort_values=g.sort_values,
        text_fields=TEXT_FIELDS,
        number_fields=NUMBER_FIELDS,
        sort_choices=SORT_CHOICES,
        sort_limit=len(SORT_FIELDS),
    ), status


@pages.get("/courses/<uuid:course_id>")
def course_detail(course_id):
    return render_course_detail(course_id, target_value=request.args.get("target_id"))


@pages.app_template_global()
def course_label(course):
    details = [
        course.get("category") or "Категория не указана",
        course.get("source_code"), course.get("source_institution"),
        course.get("source_edition"), f"…{course['id'][-8:]}",
    ]
    label = course["title"] + " · " + " · ".join(filter(None, details))
    return readable_text(label, course.get("source_code"))


@pages.app_template_filter()
def readable_text(value, imported=True):
    # Jinja по-прежнему экранирует результат как обычную строку.
    return unescape(value) if imported and isinstance(value, str) else value


@pages.get("/courses/<uuid:course_id>/suggestions")
def course_suggestions(course_id):
    size = repository.SUGGESTION_PAGE_SIZE
    page = requested_page(size)
    if page is None:
        return jsonify(error="Недопустимый номер страницы."), 400
    with course_session() as session:
        rows = repository.suggest_courses(
            session, course_id, request.args.get("q", "").strip(), page
        )
    return jsonify(
        results=[{"id": row["id"], "label": course_label(row)} for row in rows[:size]],
        next_page=page + 1 if len(rows) > size else None,
    )


def requested_page(size):
    raw = request.args.get("page", "1")
    page = request.args.get("page", 1, type=int)
    if raw != str(page) or not 1 <= page <= MAX_INTEGER // size:
        return None
    return page


def selected_course_id(value):
    try:
        return UUID(value)
    except ValueError:
        return None


def group_by_depth(courses):
    # Neo4j уже вернула каждый курс один раз и в нужном порядке.
    return [
        (depth, list(items))
        for depth, items in groupby(courses, key=lambda course: course["depth"])
    ]


def render_course_detail(
    course_id,
    *,
    target_value=None,
    relation_section=None,
    related_id=None,
    requirement_kind="mandatory",
    requirement_error=None,
    status=200,
):
    target_id = None
    selected_target = None
    path_error = None
    paths = []
    with course_session() as session:
        course = repository.get_course(session, course_id)
        if course is None:
            abort(404)
        direct = graph.direct_requirements(session, course_id)
        source_groups, source_codes = readable_requirements(course)
        source_courses = repository.find_source_courses(
            session, course, source_codes
        ) if source_codes else {}
        prerequisites = graph.all_requirements(session, course_id)
        direct_successors = graph.direct_successors(session, course_id)
        successors = graph.all_successors(session, course_id)
        selected_relation = repository.get_course(session, related_id) if related_id else None
        if target_value is not None:
            target_id = selected_course_id(target_value)
            if target_id is None:
                path_error, status = "Выберите курс из списка.", 400
            elif target_id == course_id:
                path_error, status = "Выберите курс, отличный от исходного.", 400
            elif (selected_target := repository.get_course(session, target_id)) is None:
                path_error, status = "Выбранный курс не найден.", 404
            else:
                paths = graph.dependency_paths(session, course_id, target_id)

    return render_template(
        "course_detail.html",
        course=course,
        direct=direct,
        prerequisites=group_by_depth(prerequisites),
        direct_successors=direct_successors,
        successors=group_by_depth(successors),
        relation_section=relation_section,
        selected_relation=selected_relation,
        requirement_kind=requirement_kind,
        requirement_kinds=REQUIREMENT_KINDS,
        source_groups=source_groups,
        source_courses=source_courses,
        direct_ids={item["id"] for item in direct},
        timing_labels=TIMINGS,
        selected_target=selected_target,
        requirement_error=requirement_error,
        path_error=path_error,
        paths=paths[: graph.PATH_DISPLAY_LIMIT],
        more_paths=len(paths) > graph.PATH_DISPLAY_LIMIT,
        path_limit=graph.PATH_DISPLAY_LIMIT,
    ), status


def requirement_endpoints(section, course_id, related_id):
    if section == "successors":
        return related_id, course_id
    return course_id, related_id


@pages.post("/courses/<uuid:course_id>/<any(requirements,successors):section>")
def requirement_add(course_id, section):
    incoming = section == "successors"
    field = "successor_id" if incoming else "prerequisite_id"
    label = "последующий курс" if incoming else "предварительный курс"
    related_id = selected_course_id(request.form.get(field, ""))
    kind = request.form.get("kind", "mandatory")
    if related_id is None:
        return render_course_detail(
            course_id,
            relation_section=section,
            requirement_kind=kind,
            requirement_error=f"Выберите {label} из списка.",
            status=400,
        )
    if kind not in REQUIREMENT_KINDS:
        return render_course_detail(
            course_id, relation_section=section, related_id=related_id,
            requirement_error="Выберите допустимый тип связи.", status=400,
        )

    with course_session(WRITE_ACCESS) as session:
        result = session.execute_write(
            graph.add_requirement,
            *requirement_endpoints(section, course_id, related_id),
            kind,
        )
    if result == "added":
        flash("Зависимость добавлена.", section)
        return redirect(catalog_url(
            "pages.course_detail", course_id=course_id, _anchor=section
        ), code=303)

    if result == "missing":
        message, status = f"{label.capitalize()} не найден.", 404
    else:
        message, status = REQUIREMENT_ERRORS[result]
    return render_course_detail(
        course_id,
        relation_section=section,
        related_id=related_id,
        requirement_kind=kind,
        requirement_error=message,
        status=status,
    )


@pages.post(
    "/courses/<uuid:course_id>/<any(requirements,successors):section>"
    "/<uuid:related_id>/delete"
)
def requirement_delete(course_id, section, related_id):
    with course_session(WRITE_ACCESS) as session:
        deleted = graph.delete_requirement(
            session, *requirement_endpoints(section, course_id, related_id)
        )
    if deleted:
        flash("Зависимость удалена.", section)
        return redirect(catalog_url(
            "pages.course_detail", course_id=course_id, _anchor=section
        ), code=303)
    return render_course_detail(
        course_id,
        relation_section=section,
        requirement_error="Прямая зависимость не найдена.",
        status=404,
    )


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
    flash("Курс добавлен." if course_id is None else "Изменения сохранены.", "success")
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
    flash("Курс удалён.", "success")
    return redirect(catalog_url(), code=303)


@pages.app_errorhandler(404)
def not_found(_error):
    return render_template(
        "error.html", message="Курс или страница не найдены."
    ), 404


@pages.errorhandler(503)
def database_unavailable(error):
    if request.endpoint == "pages.home":
        return render_template("index.html", total=None), 503
    message = error.description if error.description == GRAPH_TIMEOUT_MESSAGE else (
        "База данных недоступна. Повторите попытку позже."
    )
    return render_template("error.html", message=message), 503
