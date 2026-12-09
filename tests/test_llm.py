import os, sys, importlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from tests import mock_services
mock_services.start(5056)
import tests.mock_services as ms
ok = 0
def check(name, cond, extra=""):
    global ok; print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else "")); ok += bool(cond)
def fresh(**env):
    for k in ("GEMINI_API_KEY","GEMINI_MODEL","OPENAI_API_KEY","OPENAI_MODEL","LLM_PROVIDER","GOOGLE_API_KEY"): os.environ.pop(k, None)
    os.environ.update({"GEMINI_BASE_URL":"http://127.0.0.1:5056","OPENAI_BASE_URL":"http://127.0.0.1:5056", **env})
    import backend.config, backend.llm
    importlib.reload(backend.config); importlib.reload(backend.llm); ms.STATE["mode"] = set(); ms.STATE["requests"].clear()
    return backend.llm
msgs = [{"role":"user","content":"Hi"},{"role":"assistant","content":"Hello!"},{"role":"user","content":"Best time for Goa?"}]
l = fresh()
check("no key -> not configured", not l.configured())
try: l.generate("sys", msgs); check("no key -> LLMError not_configured", False)
except l.LLMError as e: check("no key -> LLMError not_configured", e.code == "not_configured" and e.status == 503)
l = fresh(GEMINI_API_KEY="test-gemini-key")
r = l.generate("SYSTEM RULES", msgs)
check("gemini: auto-discovers best flash model", r["model"] == "gemini-3.5-flash", r["model"])
gen = [q for q in ms.STATE["requests"] if q["path"].endswith(":generateContent")][0]
import json; body = json.loads(gen["body"])
check("gemini: key sent in header, not URL", gen["headers"].get("x-goog-api-key") == "test-gemini-key" and "key=" not in str(gen["query"]))
check("gemini: system prompt + roles mapped (assistant->model)", body["systemInstruction"]["parts"][0]["text"] == "SYSTEM RULES" and [c["role"] for c in body["contents"]] == ["user","model","user"])
check("gemini: reply text parsed", r["text"].startswith("[gemini] You asked: Best time for Goa?"))
l = fresh(GEMINI_API_KEY="test-gemini-key", GEMINI_MODEL="gemini-old")
r = l.generate("S", msgs); check("gemini: configured model 404 -> falls back to discovered", r["model"] == "gemini-3.5-flash", r["model"])
l = fresh(GEMINI_API_KEY="wrong")
try: l.generate("S", msgs); check("gemini: bad key -> friendly error", False)
except l.LLMError as e: check("gemini: bad key -> friendly error", e.code == "bad_key" and "GEMINI" in str(e) and "wrong" not in str(e), str(e))
l = fresh(GEMINI_API_KEY="test-gemini-key"); ms.STATE["mode"] = {"gemini_429"}
try: l.generate("S", msgs); check("gemini: quota -> rate_limit error", False)
except l.LLMError as e: check("gemini: quota -> rate_limit error", e.code == "rate_limit" and e.status == 429, e.code)
l = fresh(OPENAI_API_KEY="test-openai-key")
r = l.generate("SYSTEM RULES", msgs)
check("openai: discovers newest mini model", r["model"] == "gpt-5.5-mini", r["model"])
req = [q for q in ms.STATE["requests"] if q["path"] == "/v1/chat/completions"][0]; body = json.loads(req["body"])
check("openai: Bearer header + system first + max_completion_tokens", req["headers"]["authorization"] == "Bearer test-openai-key" and body["messages"][0] == {"role":"system","content":"SYSTEM RULES"} and "max_completion_tokens" in body)
check("openai: reply parsed", r["text"].startswith("[openai]"))
l = fresh(OPENAI_API_KEY="nope")
try: l.generate("S", msgs); check("openai: bad key -> friendly error", False)
except l.LLMError as e: check("openai: bad key -> friendly error", e.code == "bad_key")
l = fresh(OPENAI_API_KEY="test-openai-key"); ms.STATE["mode"] = {"openai_429"}
try: l.generate("S", msgs); check("openai: quota -> rate_limit", False)
except l.LLMError as e: check("openai: quota -> rate_limit", e.code == "rate_limit")
l = fresh(GEMINI_API_KEY="test-gemini-key", OPENAI_API_KEY="test-openai-key", LLM_PROVIDER="openai")
check("LLM_PROVIDER=openai respected when both keys exist", l.provider() == "openai")
l = fresh(GEMINI_API_KEY="test-gemini-key", OPENAI_API_KEY="test-openai-key")
check("auto prefers Gemini", l.provider() == "gemini")
print(f"\n{ok} checks passed")
