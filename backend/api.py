"""Read-only HTTP API for the web dashboard.

Runs Flask in a background thread. It never touches Discord or the database directly:
it serves the snapshot the bot refreshes every 20 seconds, so it is thread-safe and cheap.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable

from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.serving import make_server

from core import config
from core.utils import fmt_duration

log = logging.getLogger("rez.api")

OFFLINE_AFTER = 90  # seconds without a fresh snapshot = bot considered offline


def create_app(get_snapshot: Callable[[], dict]) -> Flask:
    app = Flask(__name__)
    origins = [o.strip() for o in config.CORS_ORIGINS.split(",")] if config.CORS_ORIGINS != "*" else "*"
    CORS(app, resources={r"/api/*": {"origins": origins}})

    def snap() -> dict:
        data = get_snapshot()
        fresh = time.time() - data.get("updatedAt", 0) < OFFLINE_AFTER
        status = data.get("status", "offline") if fresh else "offline"
        return {**data, "status": status}

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True, "time": time.time()})

    @app.get("/api/status")
    def status():
        s = snap()
        return jsonify({
            "status": s["status"],
            "version": s.get("version", config.VERSION),
            "latency": s.get("latency"),
            "updatedAt": s.get("updatedAt"),
        })

    @app.get("/api/stats")
    def stats():
        s = snap()
        started = s.get("startedAt")
        return jsonify({
            "servers": s.get("servers", 0),
            "users": s.get("users", 0),
            "commandsUsed": s.get("commandsUsed", 0),
            "uptime": fmt_duration(time.time() - started) if started and s["status"] != "offline" else "—",
        })

    @app.get("/api/commands")
    def commands_list():
        return jsonify(snap().get("commands", []))

    @app.get("/api/bank-data")
    def bank():
        return jsonify(snap().get("economy", {
            "totalUsers": 0, "totalCoins": 0, "averageBalance": 0, "topUsers": [],
        }))

    @app.get("/api/security")
    def security():
        return jsonify(snap().get("security", {
            "total": 0, "last24h": 0, "byKind": {}, "recent": [], "cases": 0, "protectedServers": 0,
        }))

    return app


def start_api(get_snapshot: Callable[[], dict]) -> None:
    server = make_server(config.API_HOST, config.API_PORT, create_app(get_snapshot), threaded=True)
    thread = threading.Thread(target=server.serve_forever, name="rez-api", daemon=True)
    thread.start()
    log.info("API listening on http://%s:%d/api", config.API_HOST, config.API_PORT)
