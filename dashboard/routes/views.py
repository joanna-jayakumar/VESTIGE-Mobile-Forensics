"""HTML views for VESTIGE Dual-Mode Platform (Landing, Explore Mode, Investigator Mode, About)."""
from __future__ import annotations

import secrets
from flask import Blueprint, current_app, render_template, session

from .. import __version__

views_bp = Blueprint("views", __name__)


def _ensure_csrf() -> str:
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_hex(24)
        session["csrf_token"] = token
    return token


@views_bp.get("/")
def landing():
    ws = current_app.extensions["vestige_ws"]
    dev = current_app.extensions["vestige_dev"]
    return render_template(
        "landing.html",
        version=__version__,
        csrf_token=_ensure_csrf(),
        case_count=len(ws.db.list_cases()),
        scenario_count=len(ws.scenarios()),
        device_mode=dev.mode,
    )


@views_bp.get("/explore")
def explore():
    return render_template(
        "explore.html",
        version=__version__,
        csrf_token=_ensure_csrf(),
    )


@views_bp.get("/investigator")
def investigator():
    return render_template(
        "index.html",
        version=__version__,
        csrf_token=_ensure_csrf(),
        workspace_path=str(current_app.config["VESTIGE_ROOT"]),
    )


@views_bp.get("/about")
def about():
    return render_template(
        "about.html",
        version=__version__,
        csrf_token=_ensure_csrf(),
    )
