from flask import Flask

from .config import Config
from .routes.web import web_bp


def create_app(config_class: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Ensure upload directory exists before handling requests.
    config_class.ensure_directories()

    app.register_blueprint(web_bp)
    return app
