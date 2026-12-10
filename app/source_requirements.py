import json
import re

RECOMMENDATION = re.compile(r"\brecommend\w*\b", re.IGNORECASE)
NON_COURSE_OPTION = re.compile(
    r"\bor\s+(?:an?\s+)?(?:equivalen\w*|consent|permission|approval|placement)", re.IGNORECASE
)
TIMINGS = {
    "before": "",
    "concurrent": "Совместное прохождение",
    "before_or_concurrent": "Предварительно или одновременно",
}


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


def readable_requirements(course):
    try:
        groups = [group["options"] for group in json.loads(
            course.get("source_prerequisite_logic", "[]")
        )]
        codes = set()
        for options in groups:
            if not isinstance(options, list) or not options:
                return [], set()
            for item in options:
                if (not isinstance(item["code"], str) or not item["code"].strip()
                        or not isinstance(item["alternative"], bool)
                        or item["timing"] not in TIMINGS):
                    return [], set()
                codes.add(item["code"])
            if len({item["code"] for item in options}) > 1 and not all(
                item["alternative"] for item in options
            ):
                return [], set()
    except (ValueError, KeyError, TypeError):
        return [], set()

    if source_confidence(course, len(codes)):
        return [], set()
    return [
        {"alternative": any(item["alternative"] for item in options), "options": options}
        for options in groups
    ], codes
