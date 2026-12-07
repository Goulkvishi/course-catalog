from secrets import token_hex

from flask import Flask

from .routes import pages


def create_app(driver):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=token_hex(32), SESSION_COOKIE_SAMESITE="Lax")
    app.extensions["neo4j"] = driver
    app.register_blueprint(pages)
    return app
