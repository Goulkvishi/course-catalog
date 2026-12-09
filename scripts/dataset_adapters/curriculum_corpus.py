"""Read and transform the two version 2 Curriculum Corpus CSV files."""

import csv
import hashlib
import json
import re
from collections import defaultdict
from uuid import NAMESPACE_URL, uuid5

DOI = "10.17632/fs2hvkps7z.2"
SCOPE_FIELDS = ("institution", "dataset", "edition")
COURSE_FIELDS = {
    "code", "title", "title_ar", "description", "description_ar", "unit", "subject",
    "prerequisites_raw", "corequisites_raw", "conditions", "prereq_source",
    "notation_quality", "prereq_operator_stated",
}
EDGE_FIELDS = {"source_prereq", "target_course", "group_index", "is_alternative", "timing", "min_grade"}
RECOMMENDATION = re.compile(r"\brecommend\w*\b", re.IGNORECASE)
NON_COURSE_OPTION = re.compile(
    r"\bor\s+(?:an?\s+)?(?:equivalen\w*|consent|permission|approval|placement)", re.IGNORECASE
)
SOURCE_FIELDS = {
    "canonical_code": "source_canonical_code", "title_ar": "source_title_ar",
    "description_ar": "source_description_ar", "credits": "source_credits",
    "contact_raw": "source_contact", "prerequisites_raw": "source_prerequisites",
    "corequisites_raw": "source_corequisites", "conditions": "source_conditions",
    "source_url": "source_url", "prereq_source": "source_parser",
    "notation_quality": "source_notation", "prereq_operator_stated": "source_operator_stated",
    "parse_warnings": "source_parse_warnings",
}


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def rows(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if not fields.union(SCOPE_FIELDS).issubset(reader.fieldnames or ()):
            raise ValueError(f"{path.name}: отсутствуют ожидаемые поля версии 2.")
        for number, row in enumerate(reader, 2):
            yield number, row


def source_key(row, field):
    return tuple((row.get(key) or "").strip() for key in (*SCOPE_FIELDS, field))


def well_formed(row):
    return None not in row and None not in row.values()


def read_courses(directory, report):
    alternatives = defaultdict(dict)
    for number, row in rows(directory / "courses.csv", COURSE_FIELDS):
        report["course_rows"] += 1
        key = source_key(row, "code")
        title = (row["title"] or "").strip() or (row["title_ar"] or "").strip()
        issue = {"entity": "course", "row": number, "source_id": key}
        if not well_formed(row) or not all(key) or not title:
            report["exclusions"].append({**issue, "reason": "invalid_course"})
            continue
        signature = hashlib.sha256(json_text(row).encode()).hexdigest()
        if signature in alternatives[key]:
            report["exclusions"].append({**issue, "reason": "duplicate_course"})
            continue
        properties = {
            "title": title, "source_institution": key[0], "source_dataset": key[1],
            "source_edition": key[2], "source_code": key[3], "source_doi": DOI,
        }
        optional = {
            "description": row["description"].strip() or row["description_ar"].strip(),
            "category": row["unit"].strip() or row["subject"].strip(),
            **{name: row.get(field, "") for field, name in SOURCE_FIELDS.items()},
        }
        properties.update({name: value for name, value in optional.items() if value.strip()})
        alternatives[key][signature] = properties

    courses = {}
    lookup = {}
    for key, variants in alternatives.items():
        if len(variants) > 1:
            report["ambiguous_course_keys"] += 1
        lookup[key] = []
        for signature, properties in variants.items():
            stable_key = (*key, signature) if len(variants) > 1 else key
            properties["source_id"] = json_text(stable_key)
            course_id = str(uuid5(NAMESPACE_URL, f"urn:doi:{DOI}:{properties['source_id']}"))
            courses[course_id] = {"id": course_id, **properties}
            lookup[key].append(course_id)
    return courses, lookup


def read_requirements(directory, report):
    requirements = defaultdict(lambda: defaultdict(list))
    seen = set()
    for number, row in rows(directory / "prereq_edges.csv", EDGE_FIELDS):
        report["requirement_rows"] += 1
        source, target = source_key(row, "target_course"), source_key(row, "source_prereq")
        issue = {"entity": "requirement", "row": number, "source_id": source, "prerequisite": target}
        index = row["group_index"] or ""
        if (not well_formed(row) or not all(source) or not all(target)
                or not re.fullmatch(r"[0-9]{1,9}", index) or row["is_alternative"] not in ("0", "1")
                or row["timing"] not in ("before", "concurrent", "before_or_concurrent")):
            report["exclusions"].append({**issue, "reason": "invalid_requirement"})
            continue
        group = int(index)
        item = {"code": target[-1], "alternative": row["is_alternative"] == "1",
                "timing": row["timing"]}
        grade = row["min_grade"].strip()
        if grade:
            item["min_grade"] = grade
        signature = (source, group, json_text(item))
        if signature in seen:
            report["exclusions"].append({**issue, "reason": "duplicate_requirement"})
            continue
        seen.add(signature)
        requirements[source][group].append((target, item, {**issue, "group": group, "option": item}))
    return requirements


def transform(directory, report):
    courses, lookup = read_courses(directory, report)
    edges = {}
    for source, groups in read_requirements(directory, report).items():
        source_ids = lookup.get(source, [])
        course = courses[source_ids[0]] if len(source_ids) == 1 else None
        if course:
            course["source_prerequisite_logic"] = json_text([
                {"index": group, "options": sorted(
                    (item for _, item, _ in items), key=json_text
                )}
                for group, items in sorted(groups.items())
            ])
        distinct_codes = {item["code"] for entries in groups.values() for _, item, _ in entries}
        reason = source_confidence(course, len(distinct_codes))
        for group, entries in groups.items():
            conflicting = (
                len({target for target, _, _ in entries}) > 1
                and any(not item["alternative"] for _, item, _ in entries)
            )
            for target, item, issue in entries:
                target_ids = lookup.get(target, [])
                if not source_ids or not target_ids:
                    exclusion = "missing_reference"
                elif len(source_ids) != 1 or len(target_ids) != 1:
                    exclusion = "ambiguous_reference"
                elif source == target:
                    exclusion = "self_reference"
                elif item["timing"] != "before":
                    exclusion = "non_prior_requirement"
                else:
                    exclusion = reason or ("ambiguous_requirement" if conflicting else None)
                if exclusion:
                    report["exclusions"].append({**issue, "reason": exclusion})
                    continue
                pair = source_ids[0], target_ids[0]
                if pair not in edges:
                    edges[pair] = {"course_id": pair[0], "prerequisite_id": pair[1],
                                   "kind": "alternative", "groups": set(), "origins": []}
                edge = edges[pair]
                if not item["alternative"]:
                    edge["kind"] = "mandatory"
                edge["groups"].add(group)
                edge["origins"].append(issue)
    return courses, list(edges.values())


def source_confidence(course, count):
    if course is None:
        return "ambiguous_reference"
    text = course.get("source_prerequisites", "")
    if RECOMMENDATION.search(text):
        return "recommendation"
    if (course.get("source_parser") == "unresolved" or NON_COURSE_OPTION.search(text)
            or course.get("source_conditions")
            or count > 1 and (course.get("source_operator_stated") != "True"
                              or course.get("source_notation") == "degraded-flat-list")):
        return "ambiguous_requirement"
    return None
