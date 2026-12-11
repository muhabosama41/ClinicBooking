from flask import Blueprint, jsonify, request, session

import chatbot
from db import get_db
from security import login_required

bp = Blueprint("chatbot", __name__, url_prefix="/chatbot")


@bp.route("/menu")
@login_required("patient")
def menu():
    lang = "ar" if request.args.get("lang") == "ar" else "en"
    return jsonify(chatbot.menu(lang))


@bp.route("/ask", methods=["POST"])
@login_required("patient")
def ask():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", ""))[:300]
    text, lang = chatbot.reply(get_db(), session["uid"], message=message,
                               intent=data.get("intent"), lang=data.get("lang", "en"))
    return jsonify(reply=text, lang=lang)
