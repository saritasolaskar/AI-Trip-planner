"""One interface for Gemini and OpenAI. Keys are read from the environment only and are never
sent to the browser. Model names change often, so unless you set GEMINI_MODEL / OPENAI_MODEL
the code asks the provider which models your key can use and tries them in order."""
import re

from . import config as C
from .http import UpstreamError, request_json


class LLMError(Exception):
    def __init__(self, message, code="error", status=502):
        super().__init__(message)
        self.code, self.status = code, status


_working = {}      # provider -> model that last worked
_discovered = {}   # provider -> candidate list


def provider():
    p = C.LLM_PROVIDER
    if p == "gemini":
        return "gemini" if C.GEMINI_API_KEY else None
    if p == "openai":
        return "openai" if C.OPENAI_API_KEY else None
    if C.GEMINI_API_KEY:
        return "gemini"
    if C.OPENAI_API_KEY:
        return "openai"
    return None


def configured():
    return provider() is not None


def _version(s):
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    return float(m.group(1)) if m else 0.0


def discover(prov):
    """Models usable for chat, best first. Result is remembered for the session."""
    if prov in _discovered:
        return _discovered[prov]
    names = []
    try:
        if prov == "gemini":
            token = ""
            for _ in range(3):
                res = request_json(f"{C.GEMINI_BASE_URL}/v1beta/models", {"pageSize": 200, **({"pageToken": token} if token else {})},
                                   headers={"x-goog-api-key": C.GEMINI_API_KEY})
                for m in res.get("models", []):
                    n = m.get("name", "").replace("models/", "")
                    bad = re.search(r"(image|tts|audio|live|embed|robotics|computer|learnlm|exp|vision|research|veo|imagen|native)", n)
                    if n.startswith("gemini-") and "generateContent" in m.get("supportedGenerationMethods", []) and not bad:
                        names.append(n)
                token = res.get("nextPageToken", "")
                if not token:
                    break
            fam = lambda n: 0 if re.search(r"flash$", n) else 1 if "flash-lite" in n else 2 if "pro" in n else 3
            names.sort(key=lambda n: (fam(n), "preview" in n, -_version(n)))
        else:
            res = request_json(f"{C.OPENAI_BASE_URL}/v1/models", headers={"Authorization": f"Bearer {C.OPENAI_API_KEY}"})
            ids = [m["id"] for m in res.get("data", [])]
            names = [i for i in ids if re.fullmatch(r"gpt-\d+(\.\d+)?-(mini|nano)", i)]
            names.sort(key=lambda n: (0 if n.endswith("mini") else 1, -_version(n)))
            if "gpt-4o-mini" in ids:
                names.append("gpt-4o-mini")
    except UpstreamError:
        names = []
    if names:
        _discovered[prov] = names      # do not remember a failed lookup
    return names


def candidates(prov):
    explicit = C.GEMINI_MODEL if prov == "gemini" else C.OPENAI_MODEL
    order = []
    for m in [_working.get(prov), explicit] + (discover(prov) if len(order) < 1 else []):
        if m and m not in order:
            order.append(m)
    return order[:5]


def _friendly(e, prov):
    msg = str(e)
    if e.status in (401, 403) or "API key not valid" in msg or "Incorrect API key" in msg:
        return LLMError(f"The AI provider rejected your API key. Check the {prov.upper()} key in your .env file.", "bad_key")
    if e.status == 429:
        return LLMError("The AI provider says the rate limit or quota is used up. Wait a minute and try again, or check your plan and billing.", "rate_limit", 429)
    if e.status and e.status >= 500:
        return LLMError("The AI provider is having problems right now. Please try again shortly.", "provider_down")
    if e.status is None:
        return LLMError("Could not reach the AI provider. Check your internet connection.", "network")
    return LLMError(f"The AI provider could not handle the request ({msg[:200]}).", "bad_request")


def _gemini(model, system, msgs, max_tokens):
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]} for m in msgs],
            "generationConfig": {"maxOutputTokens": max_tokens}}
    res = request_json(f"{C.GEMINI_BASE_URL}/v1beta/models/{model}:generateContent",
                       headers={"x-goog-api-key": C.GEMINI_API_KEY}, data=body, timeout=60)
    cands = res.get("candidates") or []
    if not cands:
        reason = (res.get("promptFeedback") or {}).get("blockReason")
        raise LLMError("The AI provider declined to answer that request." + (f" ({reason})" if reason else ""), "blocked", 422)
    parts = (cands[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    if not text:
        raise LLMError("The AI provider returned an empty answer. Please try again.", "empty")
    return text, res.get("usageMetadata")


def _openai(model, system, msgs, max_tokens):
    body = {"model": model, "messages": [{"role": "system", "content": system}] + msgs, "max_completion_tokens": max_tokens}
    hdr = {"Authorization": f"Bearer {C.OPENAI_API_KEY}"}
    try:
        res = request_json(f"{C.OPENAI_BASE_URL}/v1/chat/completions", headers=hdr, data=body, timeout=60)
    except UpstreamError as e:
        if e.status == 400 and "max_completion_tokens" in str(e):       # some older models want max_tokens
            body["max_tokens"] = body.pop("max_completion_tokens")
            res = request_json(f"{C.OPENAI_BASE_URL}/v1/chat/completions", headers=hdr, data=body, timeout=60)
        else:
            raise
    text = ((res.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    if not text.strip():
        raise LLMError("The AI provider returned an empty answer. Please try again.", "empty")
    return text.strip(), res.get("usage")


def generate(system, messages, max_tokens=2048):
    """messages: [{'role': 'user'|'assistant', 'content': str}]. Returns {text, provider, model, usage}."""
    prov = provider()
    if not prov:
        raise LLMError("The AI assistant is not set up yet. Add a Gemini or OpenAI key to your .env file (see README).", "not_configured", 503)
    last = None
    for model in candidates(prov):
        try:
            text, usage = (_gemini if prov == "gemini" else _openai)(model, system, messages, max_tokens)
            _working[prov] = model
            return {"text": text, "provider": prov, "model": model, "usage": usage}
        except LLMError:
            raise
        except UpstreamError as e:
            last = _friendly(e, prov)
            if last.code == "bad_key" or (e.status not in (404, 403, 429) and e.status is not None):
                raise last
            if e.status == 403 and last.code == "bad_key":
                raise last
            _working.pop(prov, None)
    raise last or LLMError("No usable AI model was found for your key. Set GEMINI_MODEL or OPENAI_MODEL in .env.", "no_model", 502)
