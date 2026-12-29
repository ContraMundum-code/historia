"""Flask 应用工厂。"""

from flask import Flask
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def create_app(config_object="app.config.Config"):
    app = Flask(__name__)
    app.config.from_object(config_object)
    app.json.ensure_ascii = False  # 中文不转义
    db.init_app(app)

    from app.routes.person import person_bp
    from app.routes.graph import graph_bp
    from app.routes.nlp import nlp_bp
    from app.routes.statistics import statistics_bp
    from app.routes.document import document_bp
    from app.routes.event import event_bp
    from app.routes.qa import qa_bp

    for bp in (person_bp, graph_bp, nlp_bp, statistics_bp, document_bp, event_bp,
               qa_bp):
        app.register_blueprint(bp, url_prefix="/api/v1")

    @app.after_request
    def cors(resp):  # 前端 dev server 跨域
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
        resp.headers["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
        return resp

    return app
