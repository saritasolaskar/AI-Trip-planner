"""Local imitation of the outside services (Open-Meteo, geocoding, Overpass, OSRM, Wikipedia,
Gemini, OpenAI). Responses follow each service's documented JSON format. Used ONLY by the tests,
because the development sandbox has no internet; the real services are checked by check_apis.py."""
import json
import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATE = {"requests": [], "mode": set()}


def forecast(lat, lon, n=7):
    from datetime import date, timedelta
    days = [(date.today() + timedelta(days=i)).isoformat() for i in range(n)]
    cyc = lambda base: [base[i % len(base)] for i in range(n)]
    return {"latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata", "utc_offset_seconds": 19800,
            "current_units": {"temperature_2m": "°C"},
            "current": {"time": "2026-11-03T10:15", "interval": 900, "temperature_2m": 31.2, "relative_humidity_2m": 64,
                        "apparent_temperature": 35.0, "precipitation": 0.0, "weather_code": 2, "wind_speed_10m": 11.5,
                        "wind_gusts_10m": 22.0},
            "daily_units": {"time": "iso8601"},
            "daily": {"time": days, "weather_code": cyc([2, 3, 61, 65, 95, 1, 0]),
                      "temperature_2m_max": cyc([32, 31, 29, 28, 41, 33, 34]), "temperature_2m_min": cyc([23, 22, 22, 21, 2, 23, 24]),
                      "precipitation_sum": cyc([0, 1.2, 12, 70, 5, 0, 0]), "precipitation_probability_max": cyc([5, 20, 70, 95, 80, 10, 5]),
                      "wind_speed_10m_max": cyc([14, 16, 20, 25, 30, 12, 10]), "wind_gusts_10m_max": cyc([25, 28, 35, 45, 65, 20, 18])}}


def el(kind, i, name, lat, lon, **tags):
    t = dict(tags)
    if name:
        t["name"] = name
    base = {"type": kind, "id": i, "tags": t}
    if kind == "node":
        base.update(lat=lat, lon=lon)
    else:
        base["center"] = {"lat": lat, "lon": lon}
        base["nodes"] = [1, 2, 3]
    return base


def overpass(query):
    q = urllib.parse.unquote(query)
    if '"tourism"~"^(hotel' in q:
        els = [el("node", 11, "Hotel Sea View", 15.50, 73.80, tourism="hotel", stars="3", website="https://example-hotel.test",
                  phone="+91 832 000 0000", internet_access="wlan", wheelchair="yes", air_conditioning="yes"),
               el("way", 12, "Palm Hostel", 15.52, 73.82, tourism="hostel"),
               el("node", 13, None, 15.5, 73.8, tourism="hotel")]
    elif "restaurant" in q:
        els = [el("node", 21, "Fisherman's Table", 15.49, 73.83, amenity="restaurant", cuisine="seafood;goan"),
               el("node", 22, "Chai Corner", 15.50, 73.82, amenity="cafe")]
    elif "hospital" in q:
        els = [el("node", 31, "Goa Medical College", 15.46, 73.84, amenity="hospital", phone="+91 832 245 8700"),
               el("node", 32, None, 15.48, 73.85, amenity="clinic")]
    elif '"police"' in q:
        els = [el("node", 41, "Panaji Police Station", 15.49, 73.83, amenity="police")]
    elif "pharmacy" in q:
        els = [el("node", 51, "City Pharmacy", 15.49, 73.82, amenity="pharmacy", opening_hours="Mo-Su 08:00-22:00")]
    elif "railway" in q:
        els = [el("node", 61, "Karmali Railway Station", 15.46, 73.92, railway="station")]
    else:
        els = [el("way", 71, "Fort Aguada", 15.4927, 73.7737, historic="fort", wikipedia="en:Fort Aguada", wikidata="Q5472",
                  opening_hours="Mo-Su 09:30-18:00", wheelchair="limited", fee="yes", charge="25 INR"),
               el("node", 72, "Baga Beach", 15.5553, 73.7517, natural="beach"),
               el("node", 73, "Basilica of Bom Jesus", 15.5009, 73.9116, historic="monument", wikipedia="en:Basilica of Bom Jesus",
                  website="https://example-basilica.test"),
               el("node", 74, "Chapora Fort", 15.6061, 73.7364, historic="fort"),
               el("node", 75, "Dona Paula View Point", 15.4538, 73.8083, tourism="viewpoint"),
               el("node", 76, "Fort Aguada", 15.4928, 73.7738, historic="fort"),   # duplicate name
               el("node", 77, None, 15.5, 73.8, tourism="attraction")]            # unnamed: must be dropped
    return {"version": 0.6, "generator": "mock", "elements": els}


def wiki(title):
    if title.lower().startswith("nonexistent"):
        return None
    return {"type": "standard", "title": title.replace("_", " "), "description": "Place in India",
            "extract": f"{title.replace('_', ' ')} is a notable place in India. It is popular with visitors for its history and scenery. "
                       "It has been described in many travel guides over the years and attracts many tourists.",
            "thumbnail": {"source": f"https://upload.wikimedia.org/mock/{urllib.parse.quote(title)}.jpg", "width": 320, "height": 240},
            "content_urls": {"desktop": {"page": f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title)}"}},
            "coordinates": {"lat": 15.4909, "lon": 73.8278}}


def gemini_reply(body):
    last = body["contents"][-1]["parts"][0]["text"]
    sysi = (body.get("systemInstruction") or {}).get("parts", [{}])[0].get("text", "")
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": f"[gemini] You asked: {last[:80]} | system chars: {len(sysi)}"}]},
                            "finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 8}}


def openai_reply(body):
    last = body["messages"][-1]["content"]
    sysm = body["messages"][0]["content"] if body["messages"][0]["role"] in ("system", "developer") else ""
    return {"id": "chatcmpl-mock", "object": "chat.completion", "model": body["model"],
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant",
                         "content": f"[openai] You asked: {last[:80]} | system chars: {len(sysm)}"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 8}}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _handle(self, method):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode() if n else ""
        u = urllib.parse.urlparse(self.path)
        qs = dict(urllib.parse.parse_qsl(u.query))
        STATE["requests"].append({"method": method, "path": u.path, "query": qs, "body": body,
                                  "headers": {k.lower(): v for k, v in self.headers.items()}})
        p, mode = u.path, STATE["mode"]
        if p == "/__requests":
            return self._send(200, STATE["requests"])
        if p == "/__mode":
            STATE["mode"] = set(filter(None, qs.get("set", "").split(","))); STATE["requests"].clear()
            return self._send(200, {"mode": sorted(STATE["mode"])})
        if p == "/v1/forecast":
            if "weather_down" in mode: return self._send(500, {"error": True, "reason": "mock outage"})
            return self._send(200, forecast(float(qs["latitude"]), float(qs["longitude"]), int(qs.get("forecast_days", 7))))
        if p == "/v1/search":
            name = qs.get("name", "").lower()
            res = {"pune": [{"name": "Pune", "latitude": 18.5196, "longitude": 73.8553, "country_code": "IN", "admin1": "Maharashtra"}],
                   "delhi": [{"name": "Delhi", "latitude": 28.6519, "longitude": 77.2315, "country_code": "IN", "admin1": "Delhi"}]}.get(name)
            return self._send(200, {"results": res} if res else {"generationtime_ms": 0.3})
        if p == "/api/interpreter":
            if "overpass_down" in mode: return self._send(504, {"remark": "mock timeout"})
            if "overpass_empty" in mode: return self._send(200, {"version": 0.6, "generator": "mock", "elements": []})
            if "overpass_remark" in mode:   # the real server answers 200 with a remark when a query times out
                return self._send(200, {"version": 0.6, "generator": "mock", "elements": [], "remark": "runtime error: Query timed out in \"query\" at line 3 after 26 seconds."})
            return self._send(200, overpass(dict(urllib.parse.parse_qsl(body)).get("data", body)))
        if p.startswith("/route/v1/driving/"):
            if "osrm_down" in mode: return self._send(500, {"code": "Error"})
            return self._send(200, {"code": "Ok", "routes": [{"distance": 449300.0, "duration": 27000.0,
                              "geometry": {"type": "LineString", "coordinates": [[73.85, 18.52], [73.8, 17.0], [73.83, 15.49]]}}]})
        if p.startswith("/api/rest_v1/page/summary/"):
            if "wiki_down" in mode: return self._send(500, {})
            w = wiki(urllib.parse.unquote(p.rsplit("/", 1)[1]))
            return self._send(200 if w else 404, w or {"title": "Not found."})
        if p == "/v1beta/models" and method == "GET":
            return self._send(200, {"models": [
                {"name": "models/gemini-3.5-flash", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-3.5-flash-image", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/text-embedding-9", "supportedGenerationMethods": ["embedContent"]}]})
        m = re.match(r"^/v1beta/models/([^:]+):generateContent$", p)
        if m:
            if "gemini_429" in mode: return self._send(429, {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}})
            if "gemini_badkey" in mode or self.headers.get("x-goog-api-key") != "test-gemini-key":
                return self._send(400, {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}})
            if m.group(1) == "gemini-old" : return self._send(404, {"error": {"code": 404, "message": "model not found"}})
            return self._send(200, gemini_reply(json.loads(body)))
        if p == "/v1/models" and method == "GET":
            return self._send(200, {"object": "list", "data": [{"id": i, "object": "model"} for i in
                              ("gpt-4o", "gpt-5.4-mini", "gpt-5.5-mini", "gpt-5.5", "text-embedding-3-small", "gpt-5.5-mini-2026-10-01", "gpt-5.5-nano")]})
        if p == "/v1/chat/completions":
            if "openai_429" in mode: return self._send(429, {"error": {"message": "You exceeded your current quota", "type": "insufficient_quota"}})
            if self.headers.get("Authorization") != "Bearer test-openai-key":
                return self._send(401, {"error": {"message": "Incorrect API key provided", "type": "invalid_request_error"}})
            return self._send(200, openai_reply(json.loads(body)))
        return self._send(404, {"error": "mock: no route " + p})

    def do_GET(self): self._handle("GET")
    def do_POST(self): self._handle("POST")


def start(port=5055):
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    start(5055); print("mock services on http://127.0.0.1:5055"); threading.Event().wait()
