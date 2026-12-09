import re

MAX_INTEGER = 2**63 - 1
TEXT_FIELDS = {
    "title": "Название",
    "description": "Описание",
    "category": "Категория",
}
NUMBER_FIELDS = {
    "duration": ("Длительность, ч", 1, MAX_INTEGER),
    "difficulty": ("Сложность", 1, 5),
    "price": ("Цена, руб.", 0, MAX_INTEGER),
}
SORT_FIELDS = {
    "title": TEXT_FIELDS["title"],
    "category": TEXT_FIELDS["category"],
    **{field: rules[0] for field, rules in NUMBER_FIELDS.items()},
}
SORT_DIRECTIONS = {"asc": "ASC", "desc": "DESC"}
DEFAULT_SORT = [("title", "asc")]


def parse_integer(raw, field):
    _, minimum, maximum = NUMBER_FIELDS[field]
    if not re.fullmatch(r"[+-]?[0-9]+", raw):
        raise ValueError("Введите целое число.")
    try:
        value = int(raw)
    except ValueError:
        raise ValueError("Число превышает допустимый диапазон.") from None
    if value < minimum or value > maximum:
        raise ValueError(f"Допустимый диапазон: от {minimum} до {maximum}.")
    return value


def validate_course(form):
    properties, errors = {}, {}
    for field in TEXT_FIELDS:
        value = form.get(field, "").strip()
        if value:
            properties[field] = value
        elif field == "title":
            errors[field] = "Заполните это поле."
        else:
            properties[field] = None
    for field in NUMBER_FIELDS:
        raw = form.get(field, "").strip()
        if not raw:
            properties[field] = None
            continue
        try:
            properties[field] = parse_integer(raw, field)
        except ValueError as error:
            errors[field] = str(error)
    return properties, errors


def validate_filters(args):
    filters, errors = {}, {}
    for field in TEXT_FIELDS:
        value = args.get(field, "").strip()
        if value:
            filters[field] = value

    for field in NUMBER_FIELDS:
        lower_key, upper_key = f"{field}_min", f"{field}_max"
        for key in (lower_key, upper_key):
            raw = args.get(key, "").strip()
            if not raw:
                continue
            try:
                filters[key] = parse_integer(raw, field)
            except ValueError as error:
                errors[key] = str(error)
        lower, upper = filters.get(lower_key), filters.get(upper_key)
        if lower is not None and upper is not None and lower > upper:
            errors[upper_key] = "Верхняя граница должна быть не меньше нижней."
    return filters, errors


def validate_sort(values):
    sorting, used_fields = [], set()
    for value in values:
        field, _, direction = value.partition(":")
        if field not in SORT_FIELDS or direction not in SORT_DIRECTIONS:
            raise ValueError("Выберите допустимые поле и направление сортировки.")
        if field in used_fields:
            raise ValueError("Каждое поле можно выбрать только один раз.")
        sorting.append((field, direction))
        used_fields.add(field)
    return sorting
