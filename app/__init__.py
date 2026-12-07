from flask import Flask

from .routes import pages


def create_app(driver):
    app = Flask(__name__)
    app.extensions["neo4j"] = driver
    app.register_blueprint(pages)
    return app
