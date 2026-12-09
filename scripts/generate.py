import argparse
from random import Random
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from neo4j.exceptions import DriverError, Neo4jError

from scripts.seed import load_courses

SUBJECTS = (
    "Программирование", "Базы данных", "Веб-разработка", "Анализ данных",
    "Математика", "Машинное обучение", "Сети", "Инженерия ПО",
    "Статистика", "Операционные системы", "Информационные системы", "Робототехника",
)
TOPICS = (
    "Введение в дисциплину", "Лабораторный практикум", "Разбор методов",
    "Прикладные задачи", "Проектирование решений", "Оценка результатов",
)


def generate_courses(count, categories, max_prerequisites, max_depth,
                     missing_rate, alternative_rate, seed):
    rng = Random(seed)
    courses = []
    for index in range(count):
        category_index = index % categories
        series, subject = divmod(category_index, len(SUBJECTS))
        category = SUBJECTS[subject]
        if series:
            category += f" · направление {series + 1}"
        topic = TOPICS[(index // categories) % len(TOPICS)]
        course = {
            "id": str(uuid5(NAMESPACE_URL, f"urn:course-catalog:synthetic:{seed}:{index}")),
            "title": f"{category} · {topic} {index + 1}",
        }
        optional = {
            "category": category,
            "description": f"{topic}. Учащиеся изучают подходы по направлению «{category}» "
                           "и проверяют их на практических заданиях.",
            "duration": rng.choice((8, 12, 16, 24, 32, 48, 64)),
            "difficulty": rng.randint(1, 5),
            "price": rng.choice((0, 0, 900, 1800, 3200, 6500, 12000)),
        }
        course.update({key: value for key, value in optional.items() if rng.random() >= missing_rate})
        courses.append(course)
    dependencies, depth = generate_dependencies(
        courses, max_prerequisites, max_depth, alternative_rate, rng
    )
    return courses, dependencies, depth


def generate_dependencies(courses, max_prerequisites, max_depth, alternative_rate, rng):
    if not max_prerequisites or not max_depth:
        return [], 0
    dependencies = []
    depths = {}
    # Cohorts keep the default graph sparse and limit the number of paths.
    cohort_size = max(24, min(len(courses), (max_depth + 1) * 4))
    for start in range(0, len(courses), cohort_size):
        cohort = [course["id"] for course in courses[start:start + cohort_size]]
        if len(cohort) >= 5:
            cohort.pop()  # An isolated course in every complete cohort.
        width = min(max_depth + 1, len(cohort))
        if len(cohort) >= 4 and max_prerequisites >= 2:
            width = max(2, min(width, len(cohort) - 1))
        layers = [cohort[index::width] for index in range(width)]
        if width >= 3 and max_prerequisites >= 2 and len(layers[1]) == 1 and len(cohort) >= 4:
            donor = next(layer for layer in layers if len(layer) > 1)
            layers[1].append(donor.pop())
        for index, layer in enumerate(layers[1:], 1):
            previous = layers[index - 1]
            for position, course_id in enumerate(layer):
                targets = [previous[0]] if position == 0 or index == 1 and position == 1 else []
                if index == 2 and position == 0 and max_prerequisites >= 2 and len(previous) >= 2:
                    targets.append(previous[1])
                pool = [target for target in previous if target not in targets]
                count = min(max_prerequisites - len(targets), len(pool), rng.choice((0, 1, 1, 2)))
                targets.extend(rng.sample(pool, count))
                if not targets:
                    continue
                depths[course_id] = 1 + max(depths.get(target, 0) for target in targets)
                dependencies.extend({
                    "course_id": course_id, "prerequisite_id": target,
                    "kind": "alternative" if rng.random() < alternative_rate else "mandatory",
                } for target in targets)
    return dependencies, max(depths.values(), default=0)


def main():
    parser = argparse.ArgumentParser(description="Сгенерировать курсы и связи в пустой Neo4j.")
    parser.add_argument("--count", type=int, default=1000, help="Количество курсов, по умолчанию 1000.")
    parser.add_argument("--categories", type=int, help="Число направлений, по умолчанию до 8.")
    parser.add_argument("--max-prerequisites", type=int, default=3, help="Максимум прямых требований, 3.")
    parser.add_argument("--max-depth", type=int, default=6, help="Максимум переходов в цепочке, 6.")
    parser.add_argument("--missing-rate", type=float, default=.2, help="Доля пропусков полей, 0.2.")
    parser.add_argument("--alternative-rate", type=float, default=.15, help="Доля альтернатив, 0.15.")
    parser.add_argument("--seed", type=int, default=42, help="Начальное значение генератора, 42.")
    args = parser.parse_args()
    if args.categories is None:
        args.categories = min(args.count, 8)
    if not 1 <= args.categories <= args.count:
        parser.error("Число курсов положительное, число категорий от 1 до числа курсов.")
    if min(args.max_prerequisites, args.max_depth) < 0:
        parser.error("Ограничения числа связей и глубины должны быть неотрицательными.")
    if not (0 <= args.missing_rate <= 1 and 0 <= args.alternative_rate <= 1):
        parser.error("Доли должны находиться в диапазоне от 0 до 1.")

    start = perf_counter()
    courses, dependencies, depth = generate_courses(**vars(args))
    prepared = perf_counter()
    try:
        counts = load_courses(courses, dependencies)
    except (DriverError, Neo4jError, ValueError) as error:
        raise SystemExit(f"Наполнение не выполнено ({type(error).__name__}).") from None
    if counts is None:
        raise SystemExit("В базе уже есть данные. Наполнение пропущено.")
    alternative = sum(edge["kind"] == "alternative" for edge in dependencies)
    print(f"Курсов: {counts[0]}. Обязательных связей: {counts[1] - alternative}. "
          f"Альтернативных: {alternative}. Глубина: {depth}.")
    print(f"Генерация: {prepared - start:.3f} с. Загрузка: {perf_counter() - prepared:.3f} с.")


if __name__ == "__main__":
    main()
