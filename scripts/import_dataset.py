import argparse
import csv
import json
from collections import Counter, defaultdict, deque
from pathlib import Path
from time import perf_counter

from neo4j.exceptions import DriverError, Neo4jError

from scripts.dataset_adapters.curriculum_corpus import DOI, transform
from scripts.seed import load_courses

OPTIONAL_FIELDS = ("description", "category", "duration", "difficulty", "price")
EXCLUSION_REASONS = (
    "invalid_course", "duplicate_course", "invalid_requirement", "duplicate_requirement",
    "missing_reference", "ambiguous_reference", "self_reference", "non_prior_requirement",
    "recommendation", "ambiguous_requirement", "outside_selection", "outside_subgraph", "cycle",
)


def select_courses(courses, edges, institution, edition, limit):
    eligible = {
        course_id for course_id, course in courses.items()
        if (not institution or institution.casefold() in (
            course["source_institution"].casefold(),
            course["source_dataset"].split("@")[0].casefold(),
        )) and (not edition or course["source_edition"] == edition)
    }
    if not eligible:
        raise ValueError("По выбранному учреждению и редакции нет курсов.")
    if limit is None or limit >= len(eligible):
        return eligible

    neighbors = defaultdict(set)
    for edge in edges:
        source, target = edge["course_id"], edge["prerequisite_id"]
        if source in eligible and target in eligible:
            neighbors[source].add(target)
            neighbors[target].add(source)
    # Обход начинается со связных курсов, затем переходит к другим компонентам.
    ranked = sorted(eligible, key=lambda node: (-len(neighbors[node]), courses[node]["source_id"]))
    selected = set()
    for root in ranked:
        if root in selected:
            continue
        frontier = deque([root])
        selected.add(root)
        while frontier and len(selected) < limit:
            node = frontier.popleft()
            for neighbor in sorted(neighbors[node] - selected):
                frontier.append(neighbor)
                selected.add(neighbor)
                if len(selected) == limit:
                    break
        if len(selected) == limit:
            break
    return selected


def reachable(adjacency, start, target):
    stack, visited = [start], {start}
    while stack:
        for node in adjacency.get(stack.pop(), ()):
            if node == target:
                return True
            if node not in visited:
                visited.add(node)
                stack.append(node)
    return False


def clean_graph(courses, edges, selected, report):
    adjacency = defaultdict(set)
    kept = []
    for edge in sorted(edges, key=lambda e: (
        e["kind"] == "alternative", courses[e["course_id"]]["source_id"],
        courses[e["prerequisite_id"]]["source_id"],
    )):
        source, target = edge["course_id"], edge["prerequisite_id"]
        if source not in selected or target not in selected:
            reason = "outside_subgraph" if source in selected or target in selected else "outside_selection"
        elif reachable(adjacency, target, source):
            reason = "cycle"
            report["cycles_detected"] += 1
        else:
            adjacency[source].add(target)
            kept.append({key: value for key, value in edge.items() if key != "origins"})
            kept[-1]["groups"] = sorted(edge["groups"])
            continue
        report["exclusions"].extend({**issue, "reason": reason} for issue in edge["origins"])
    return kept, max_depth(selected, adjacency)


def max_depth(nodes, prerequisites):
    remaining = {node: len(prerequisites.get(node, ())) for node in nodes}
    successors = defaultdict(list)
    for source, targets in prerequisites.items():
        for target in targets:
            successors[target].append(source)
    frontier = deque(node for node, count in remaining.items() if count == 0)
    depth = dict.fromkeys(nodes, 0)
    processed = 0
    while frontier:
        node = frontier.popleft()
        processed += 1
        for successor in successors[node]:
            depth[successor] = max(depth[successor], depth[node] + 1)
            remaining[successor] -= 1
            if remaining[successor] == 0:
                frontier.append(successor)
    if processed != len(nodes):
        raise ValueError("После очистки в наборе остался цикл.")
    return max(depth.values(), default=0)


def prepare_import(directory, institution=None, edition=None, limit=None):
    report = {
        "source": "https://data.mendeley.com/datasets/fs2hvkps7z/2",
        "doi": DOI, "version": 2, "scope": {"institution": institution, "edition": edition, "limit": limit},
        "course_rows": 0, "requirement_rows": 0, "ambiguous_course_keys": 0,
        "cycles_detected": 0, "exclusions": [],
    }
    courses, edges = transform(directory, report)
    selected = select_courses(courses, edges, institution, edition, limit)
    report["exclusions"].extend(
        {"entity": "course", "source_id": json.loads(course["source_id"]), "reason": "outside_selection"}
        for course_id, course in courses.items() if course_id not in selected
    )
    kept, depth = clean_graph(courses, edges, selected, report)
    ready = [courses[node] for node in sorted(selected)]
    reasons = dict.fromkeys(EXCLUSION_REASONS, 0)
    for issue in report["exclusions"]:
        reasons[issue["reason"]] += 1
    kinds = Counter(edge["kind"] for edge in kept)
    report.update(
        selected_courses=len(ready), mandatory_relationships=kinds["mandatory"],
        alternative_relationships=kinds["alternative"], excluded_for_cycles=report["cycles_detected"],
        maximum_depth=depth, exclusion_counts=reasons,
        combined_group_occurrences=sum(len(edge["origins"]) - 1 for edge in edges),
        filled_properties={field: sum(field in course for course in ready) for field in (
            "id", "title", *OPTIONAL_FIELDS, "source_code", "source_institution",
            "source_edition", "source_prerequisites", "source_prerequisite_logic",
        )},
    )
    return ready, kept, report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Импортировать Curriculum Corpus v2 из двух CSV.")
    parser.add_argument("directory", type=Path, help="Каталог с courses.csv и prereq_edges.csv.")
    parser.add_argument("--institution", help="Полное название учреждения или часть dataset до @.")
    parser.add_argument("--edition", help="Редакция в исходном виде, например 2025-26.")
    parser.add_argument("--limit", type=int, help="Максимальное число курсов в связанном поднаборе.")
    parser.add_argument("--dry-run", action="store_true", help="Проверить и подготовить без подключения к Neo4j.")
    parser.add_argument("--report", type=Path, help="Файл JSON. По умолчанию отчёт выводится в stdout.")
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit должен быть положительным числом.")
    start = perf_counter()
    try:
        courses, edges, report = prepare_import(args.directory, args.institution, args.edition, args.limit)
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        raise SystemExit(f"Чтение датасета не выполнено: {error}") from None
    report.update(processing_seconds=round(perf_counter() - start, 3), loading_seconds=0,
                  loaded_courses=0, loaded_relationships=0, status="dry_run")
    if not args.dry_run:
        load_start = perf_counter()
        try:
            counts = load_courses(courses, edges)
            if counts is None:
                report["status"] = "nonempty_database"
            else:
                report.update(loaded_courses=counts[0], loaded_relationships=counts[1], status="loaded")
        except (DriverError, Neo4jError, ValueError) as error:
            report.update(status="load_error", error_type=type(error).__name__)
        report["loading_seconds"] = round(perf_counter() - load_start, 3)
    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report:
        try:
            args.report.write_text(output + "\n", encoding="utf-8")
        except OSError as error:
            print(output)
            raise SystemExit(f"Статус {report['status']}. Не удалось сохранить отчёт: {error}") from None
    else:
        print(output)
    if report["status"] == "nonempty_database":
        raise SystemExit("В базе уже есть данные. Импорт пропущен.")
    if report["status"] == "load_error":
        raise SystemExit(f"Загрузка не выполнена ({report['error_type']}).")


if __name__ == "__main__":
    main()
