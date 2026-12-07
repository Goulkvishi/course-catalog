import os
import signal

from neo4j.exceptions import DriverError, Neo4jError

from app import create_app
from app.database import create_driver, ensure_schema


def stop_server(_signal, _frame):
    # При остановке контейнера выходим из контекста и закрываем драйвер.
    raise SystemExit(0)


def main():
    signal.signal(signal.SIGTERM, stop_server)
    try:
        with create_driver() as driver:
            ensure_schema(driver)
            app = create_app(driver)
            app.run(
                host=os.environ.get("FLASK_HOST", "127.0.0.1"),
                port=5000,
                debug=False,
            )
    except (DriverError, Neo4jError, ValueError):
        raise SystemExit(
            "Не удалось инициализировать Neo4j. Проверьте подключение и схему базы."
        ) from None


if __name__ == "__main__":
    main()
