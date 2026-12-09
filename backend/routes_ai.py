"""AI routes: the assistant chat and the trip planner."""
import time
from collections import deque

from flask import Blueprint, jsonify, request

from . import assistant, llm, planner
from .http import UpstreamError

bp = Blueprint("ai", __name__)
DEPS = {}                 # filled by api.py: {'crowd': fn, 'live': fn}
_calls = deque()
CHAT_PER_MINUTE = 20


def init(deps):
    DEPS.update(deps)


def _err(message, status=400, **extra):
    return jsonify({"error": message, **extra}), status


@bp.post("/api/chat")
def chat():
    now = time.time()
    while _calls and now - _calls[0] > 60:
        _calls.popleft()
    if len(_calls) >= CHAT_PER_MINUTE:
        return _err("Too many messages in a minute. Please wait a little.", 429)
    body = request.get_json(silent=True) or {}
    lang = body.get("lang") if body.get("lang") in assistant.LANGUAGES else "en"
    if not llm.configured():
        return _err("The AI assistant is not set up yet. Add a Gemini or OpenAI key to the .env file and restart (see README).", 503, code="not_configured")
    _calls.append(now)
    try:
        return jsonify(assistant.chat(body.get("messages"), lang, DEPS))
    except ValueError as e:
        return _err(str(e))
    except llm.LLMError as e:
        return _err(str(e), e.status, code=e.code)
    except UpstreamError as e:
        return _err("A data service failed while preparing the answer. Please try again.", 502, detail=str(e))


@bp.post("/api/plan")
def plan():
    try:
        return jsonify(planner.plan(request.get_json(silent=True) or {}, DEPS))
    except ValueError as e:
        return _err(str(e))
