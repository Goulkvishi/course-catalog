from uuid import NAMESPACE_URL, uuid5

PROGRAMMING = "Программирование"
DATABASES = "Базы данных"
WEB = "Веб-разработка"
MATH = "Математика и статистика"
DATA = "Анализ данных"
ML = "Машинное обучение"

# Код, название, описание, категория, часы, сложность, цена, коды требований.
# Каждый предварительный курс объявлен выше курса, который его требует.
COURSE_ROWS = (
    (
        "python_intro", "Основы Python",
        "Переменные, условия, циклы и функции на учебных задачах.",
        PROGRAMMING, 24, 1, 0, (),
    ),
    (
        "git_basics", "Контроль версий в Git",
        "Коммиты, ветки и разрешение конфликтов на примере локального проекта.",
        PROGRAMMING, 12, 1, 900, (),
    ),
    (
        "algorithms_basics", "Основы алгоритмов",
        "Поиск, сортировка и оценка сложности алгоритмов на Python.",
        PROGRAMMING, 32, 2, 2900, ("python_intro",),
    ),
    (
        "python_oop", "Объектно-ориентированный Python",
        "Классы, композиция и организация кода небольшого приложения.",
        PROGRAMMING, 28, 2, 3200, ("python_intro",),
    ),
    (
        "python_testing", "Тестирование программ на Python",
        "Модульные тесты, фикстуры и параметризация в pytest.",
        PROGRAMMING, 20, 3, 3800, ("python_oop", "git_basics"),
    ),
    (
        "data_structures", "Структуры данных на Python",
        "Стеки, очереди, хеш-таблицы и деревья с оценкой операций.",
        PROGRAMMING, 36, 3, 4700, ("algorithms_basics", "python_oop"),
    ),
    (
        "python_concurrency", "Параллельное программирование на Python",
        "Потоки, процессы и проверка корректности параллельных задач.",
        PROGRAMMING, 48, 4, 7200, ("data_structures", "python_testing"),
    ),
    (
        "database_intro", "Введение в базы данных",
        "Таблицы, документы и графы на примерах предметных областей.",
        DATABASES, 16, 1, 0, (),
    ),
    (
        "sql_basics", "Основы SQL",
        "Выборка, соединения таблиц и группировка результатов.",
        DATABASES, 28, 2, 2400, ("database_intro",),
    ),
    (
        "relational_design", "Проектирование реляционных баз",
        "Ключи, ограничения целостности и нормализация схемы.",
        DATABASES, 36, 3, 4600, ("sql_basics",),
    ),
    (
        "sql_advanced", "Продвинутые запросы SQL",
        "Оконные функции, общие табличные выражения и планы запросов.",
        DATABASES, 40, 4, 6400, ("relational_design",),
    ),
    (
        "database_transactions", "Транзакции и изоляция",
        "Атомарность операций, уровни изоляции и разбор аномалий чтения.",
        DATABASES, 30, 4, 5500, ("sql_advanced",),
    ),
    (
        "nosql_overview", "Нереляционные модели данных",
        "Сравнение документной, графовой и ключ-значение моделей.",
        DATABASES, 24, 2, 2100, ("database_intro",),
    ),
    (
        "cypher_basics", "Основы Neo4j и Cypher",
        "Узлы, связи, шаблоны MATCH и поиск путей в графе свойств.",
        DATABASES, 32, 3, 4900, ("nosql_overview",),
    ),
    (
        "graph_modeling", "Моделирование графов в Neo4j",
        "Проектирование меток, типов связей и ограничений на примере каталога.",
        DATABASES, 44, 4, 6900, ("cypher_basics", "relational_design"),
    ),
    (
        "web_basics", "Основы веба и HTTP",
        "URL, методы HTTP и коды ответа на примерах запросов браузера.",
        WEB, 14, 1, 0, (),
    ),
    (
        "html_css", "Разметка HTML и стили CSS",
        "Семантическая разметка, формы и адаптивная вёрстка.",
        WEB, 30, 2, 2600, ("web_basics",),
    ),
    (
        "javascript_basics", "JavaScript для веб-страниц",
        "Работа с DOM, событиями и формами в браузере.",
        WEB, 34, 3, 4300, ("html_css",),
    ),
    (
        "flask_basics", "Веб-приложения на Flask",
        "Маршруты, шаблоны Jinja и обработка форм на стороне сервера.",
        WEB, 36, 3, 5300, ("html_css", "python_oop"),
    ),
    (
        "rest_api", "Проектирование REST API",
        "Ресурсы, коды HTTP и операции над записями учебного сервиса.",
        WEB, 32, 4, 5900, ("flask_basics", "sql_basics"),
    ),
    (
        "flask_neo4j", "Интеграция Flask и Neo4j",
        "Подключение драйвера и отображение графовых данных в веб-приложении.",
        WEB, 48, 5, 8500, ("graph_modeling", "rest_api"),
    ),
    (
        "discrete_math", "Дискретная математика",
        "Множества, отношения, логика и базовые свойства графов.",
        MATH, 40, 2, 1800, (),
    ),
    (
        "linear_algebra", "Линейная алгебра",
        "Векторы, матрицы и решение систем линейных уравнений.",
        MATH, 44, 2, 3200, (),
    ),
    (
        "probability", "Теория вероятностей",
        "Условная вероятность, случайные величины и распределения.",
        MATH, 38, 2, 2700, (),
    ),
    (
        "statistics_basics", "Описательная статистика",
        "Выборочные характеристики, распределения и интерпретация данных.",
        MATH, 24, 2, 0, ("probability",),
    ),
    (
        "statistical_inference", "Статистический вывод",
        "Доверительные интервалы, проверка гипотез и ошибки первого рода.",
        MATH, 36, 3, 4400, ("statistics_basics",),
    ),
    (
        "optimization", "Численные методы оптимизации",
        "Градиентный спуск и сходимость на задачах с несколькими переменными.",
        MATH, 42, 4, 6100, ("linear_algebra",),
    ),
    (
        "numpy", "Вычисления с NumPy",
        "Массивы, векторизация и матричные операции в Python.",
        DATA, 20, 2, 1900, ("python_intro", "linear_algebra"),
    ),
    (
        "pandas", "Обработка таблиц в pandas",
        "Индексация, группировка и объединение табличных данных.",
        DATA, 30, 3, 3500, ("numpy",),
    ),
    (
        "data_cleaning", "Подготовка данных к анализу",
        "Проверка типов, заполнение пропусков и устранение дубликатов.",
        DATA, 28, 3, 3900, ("pandas", "sql_basics"),
    ),
    (
        "data_visualization", "Визуализация данных",
        "Выбор графиков для распределений, сравнений и временных рядов.",
        DATA, 24, 3, 3100, ("pandas", "statistics_basics"),
    ),
    (
        "exploratory_analysis", "Разведочный анализ данных",
        "Выявление закономерностей и проверка гипотез на учебной выборке.",
        DATA, 40, 4, 6200,
        ("data_cleaning", "data_visualization", "statistical_inference"),
    ),
    (
        "ab_testing", "Анализ A/B-экспериментов",
        "Размер выборки, сравнение групп и интерпретация эксперимента.",
        DATA, 36, 4, 5700, ("exploratory_analysis", "statistical_inference"),
    ),
    (
        "data_pipelines", "Конвейеры обработки данных",
        "Загрузка данных, проверка преобразований и повторяемость обработки.",
        DATA, 50, 5, 8200, ("data_cleaning", "python_testing", "sql_advanced"),
    ),
    (
        "machine_learning_intro", "Введение в машинное обучение",
        "Признаки, обучающая выборка и постановка задачи обучения.",
        ML, 34, 3, 4900, ("exploratory_analysis", "optimization"),
    ),
    (
        "regression", "Регрессионные модели",
        "Линейная регрессия, регуляризация и ошибки прогнозов.",
        ML, 40, 4, 6900, ("machine_learning_intro", "linear_algebra"),
    ),
    (
        "classification", "Модели классификации",
        "Логистическая регрессия, деревья решений и пороги классификации.",
        ML, 42, 4, 7300, ("machine_learning_intro", "statistical_inference"),
    ),
    (
        "model_evaluation", "Оценка качества моделей",
        "Сравнение метрик и перекрёстная проверка регрессии и классификации.",
        ML, 36, 4, 6500, ("regression", "classification"),
    ),
    (
        "feature_engineering", "Конструирование признаков",
        "Кодирование категорий, масштабирование и контроль утечки данных.",
        ML, 46, 5, 7900, ("regression", "classification", "data_cleaning"),
    ),
    (
        "ml_project", "Практикум по машинному обучению",
        "Подготовка данных, сравнение моделей и оформление итогов проекта.",
        ML, 64, 5, 12900,
        ("model_evaluation", "feature_engineering", "data_pipelines"),
    ),
)


def build_seed_data():
    courses = []
    dependencies = []
    ids_by_key = {}

    for row in COURSE_ROWS:
        key, title, description, category, duration, difficulty, price, required = row
        course_id = str(uuid5(NAMESPACE_URL, f"urn:course-catalog:seed:{key}"))
        courses.append({
            "id": course_id,
            "title": title,
            "description": description,
            "category": category,
            "duration": duration,
            "difficulty": difficulty,
            "price": price,
        })

        # Поиск только среди предыдущих строк исключает самоссылки и циклы.
        for prerequisite in required:
            dependencies.append({
                "course_id": course_id,
                "prerequisite_id": ids_by_key[prerequisite],
            })
        ids_by_key[key] = course_id

    return courses, dependencies
