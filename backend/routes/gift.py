from flask import Blueprint, render_template, jsonify, session

import gift_service as svc

gift_bp = Blueprint("gift", __name__)


def _guard():
    return None if session.get("logged_in") else (jsonify(error="unauthorized"), 401)


@gift_bp.route("/gift")
def gift_page():
    return render_template("gift.html")


@gift_bp.route("/api/gift/tickets")
def api_tickets():
    if (g := _guard()): return g
    return jsonify(tickets=svc.list_tickets())


@gift_bp.route("/api/gift/tickets/<int:tid>/use", methods=["POST", "DELETE"])
def api_use(tid):
    """POST = mark the ticket used, DELETE = make it available again."""
    if (g := _guard()): return g
    from flask import request
    try:
        svc.set_used(tid, request.method == "POST")
    except LookupError as e:
        return jsonify(error=str(e)), 404
    return jsonify(ok=True)
