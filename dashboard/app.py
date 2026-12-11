"""VESTIGE Flask application factory and local server entry point."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from flask import Flask

from .routes.api import api_bp
from .routes.views import views_bp
from .services.device import DeviceManager
from .services.explore import ExploreManager
from .services.tamper import TamperLab
from .services.workspace import Workspace


def create_app(config: dict | None = None) -> Flask:
    root = Path(__file__).resolve().parents[1]
    app = Flask(
        __name__,
        template_folder=str(Path(__file__).resolve().parent / "templates"),
        static_folder=str(Path(__file__).resolve().parent / "static"),
    )
    app.config.update(
        SECRET_KEY=os.environ.get("VESTIGE_SECRET_KEY") or secrets.token_hex(32),
        MAX_CONTENT_LENGTH=128 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        VESTIGE_ROOT=root,
        VESTIGE_EVIDENCE_DIR=root / "evidence",
        VESTIGE_REPORTS_DIR=root / "reports",
        VESTIGE_SAMPLE_DIR=root / "sample_data",
        VESTIGE_DB_PATH=root / "evidence" / "vestige_cases.sqlite3",
    )
    if config:
        app.config.update(config)

    ws = Workspace(
        root=Path(app.config["VESTIGE_ROOT"]),
        evidence_dir=Path(app.config["VESTIGE_EVIDENCE_DIR"]),
        reports_dir=Path(app.config["VESTIGE_REPORTS_DIR"]),
        sample_dir=Path(app.config["VESTIGE_SAMPLE_DIR"]),
        db_path=Path(app.config["VESTIGE_DB_PATH"]),
    )
    app.extensions["vestige_ws"] = ws
    app.extensions["vestige_lab"] = TamperLab(ws)
    app.extensions["vestige_dev"] = DeviceManager(live_dir=Path(app.config["VESTIGE_EVIDENCE_DIR"]) / "live_streams")
    app.extensions["vestige_explore"] = ExploreManager(sample_dir=Path(app.config["VESTIGE_SAMPLE_DIR"]))

    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)

    @app.after_request
    def _security_headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "font-src 'self'; "
            "connect-src 'self'"
        )
        return resp

    return app


def main():
    host = os.environ.get("VESTIGE_HOST", "127.0.0.1")
    port = int(os.environ.get("VESTIGE_PORT", "5050"))
    app = create_app()
    print(f"VESTIGE Mobile Interaction Forensics workstation running at http://{host}:{port}/")
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
