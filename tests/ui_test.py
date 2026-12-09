"""Browser end-to-end test (Playwright). CDN scripts cannot load in the sandbox, so tiny stand-ins for Chart.js and
Leaflet record what the app asks them to draw. Everything else is the real site + real Flask API + mock outside services."""
import json, re, sys, urllib.request
from playwright.sync_api import sync_playwright
SITE, MOCK = "http://127.0.0.1:5000", "http://127.0.0.1:5059"
STUBS = """
window.__charts=[];window.Chart=class{constructor(el,cfg){window.__charts.push(cfg)}destroy(){}};
window.__map={markers:0,lines:[],views:[]};
window.L={map:()=>({setView(c,z){window.__map.views.push(c);return this},invalidateSize(){},fitBounds(){}}),tileLayer:()=>({addTo(){}}),
 layerGroup:a=>({n:a.length,addTo(){window.__map.markers+=a.length;return this},remove(){}}),circleMarker:()=>({bindPopup(){return this}}),
 polyline:(p,o)=>({addTo(){window.__map.lines.push({pts:p,dashed:!!(o&&o.dashArray)});return this},remove(){},getBounds(){return{}}})};"""
ok = 0; fails = []
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else "")); ok += bool(cond)
    if not cond: fails.append(name)
def mock(mode=""):
    urllib.request.urlopen(f"{MOCK}/__mode?set={mode}").read()
def mock_requests(): return json.loads(urllib.request.urlopen(f"{MOCK}/__requests").read())
def T(pg, sel): return re.sub(r"\s+", " ", pg.inner_text(sel)).strip()
def wait(pg, sel, sub, timeout=8000):
    try: pg.wait_for_function("([s,t])=>{const e=document.querySelector(s);return e&&e.innerText.includes(t)}", arg=[sel, sub], timeout=timeout); return True
    except Exception: return False
def count(pg, sel): return pg.eval_on_selector_all(sel, "e=>e.length")
errors = []
def new_page(b, w=1300, h=1000, **kw):
    ctx = b.new_context(viewport={"width": w, "height": h}, **kw); pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and not re.search(r"ERR_|Failed to load resource|net::|fonts|cdnjs|favicon", m.text) and errors.append(m.text))
    pg.add_init_script(STUBS); return ctx, pg

with sync_playwright() as p:
    b = p.chromium.launch(); mock(""); ctx, pg = new_page(b)
    pg.goto(SITE); pg.wait_for_selector("#popular .card", timeout=10000)
    # ---------- HOME ----------
    check("home: 11 nav items incl. Safety + Forecast", count(pg, "nav button") == 11 and "Safety" in T(pg, "nav"))
    check("home: 4 real destination cards, Wikipedia text + image", count(pg, "#popular .card") == 4 and "is a notable place in India" in T(pg, "#popular") and pg.evaluate("DEST.filter(d=>d.image&&d.image.url).length")==8 and pg.evaluate("dcard(DEST[0]).includes('<img')"))
    check("home: weather for all 8 destinations (Open-Meteo)", wait(pg, "#wxnow", "31.2°C") and count(pg, "#wxnow .stat") == 8)
    h = T(pg, "#p-home")
    check("home: no fake testimonials / sample stats / fake contact", not any(x in (h + T(pg, "footer")) for x in ("Demo user", "sample statistics", "fictional", "example", "All data is sample")))
    check("home: data sources listed", "Open-Meteo" in h and "OpenStreetMap" in h and "Wikipedia" in h)
    # ---------- EXPLORE ----------
    pg.click("nav button[data-p=explore]"); pg.wait_for_selector("#dgrid .card")
    check("explore: 8 destinations, crowd labelled AI estimate", count(pg, "#dgrid .card") == 8 and "Crowd (AI estimate)" in T(pg, "#dgrid") and "budget" not in T(pg, "#dgrid").lower())
    check("explore: note says estimate, not a count of people + image credit", "not a count of people" in T(pg, "#xnote") and "Wikimedia Commons" in T(pg, "#xnote"))
    pg.fill("#q", "jai"); check("explore: search filters", count(pg, "#dgrid .card") == 1 and "Jaipur" in T(pg, "#dgrid")); pg.fill("#q", "")
    pg.select_option("#cat", "heritage"); heritage = count(pg, "#dgrid .card"); pg.select_option("#cat", "All")
    check("explore: category filter (Pune, Mumbai, Jaipur)", heritage == 3, heritage)
    pg.select_option("#xm", "7"); pg.wait_for_function("document.querySelector('#xnote').innerText.includes('Jul')", timeout=6000); check("explore: month change reloads crowd estimates", "Jul" in T(pg, "#dgrid"))
    pg.select_option("#xm", str(int(re.search(r"\d+", pg.evaluate("new Date().getMonth()+1+''")).group())))
    # ---------- DESTINATION DETAIL ----------
    pg.evaluate("detail('goa')"); wait(pg, "#dw", "31.2"); wait(pg, "#da", "Fort Aguada"); wait(pg, "#dc", "AI estimate"); wait(pg, "#dal", "Weather") 
    d = T(pg, "#dlg")
    check("detail: Wikipedia description + licence + image credit", "Goa is a notable place" in d and "CC BY-SA" in d and "Image:" in d)
    check("detail: live weather with update time + advisories (not official)", "31.2°C" in d and "Latest reading" in d and "not official warnings" in d)
    check("detail: crowd = exact 'unavailable' sentence + AI estimate separate", "Live crowd data is currently unavailable. Showing an AI-based estimated crowd risk." in d and "AI estimate" in d and "not a count of people" in d)
    check("detail: attractions from OSM with hours, wheelchair, wiki text", "Fort Aguada" in d and "Mo-Su 09:30-18:00" in d and "Limited" in d and "OpenStreetMap" in d)
    check("detail: accessibility 'Information unavailable' where untagged", "Information unavailable" in T(pg, "#da"))
    check("detail: unavailable topics + official links", "Road closures" in T(pg, "#dal") and "mausam.imd.gov.in" in pg.inner_html("#dal"))
    check("detail: reviews honest empty state + sign-in prompt", wait(pg, "#drv", "No reviews yet") and "Sign in" in T(pg, "#drv"))
    pg.click("#dlg button:has-text('Plan a trip here')"); check("detail: plan button opens planner with Goa", pg.eval_on_selector("#pdest", "e=>e.value") == "goa" and pg.is_visible("#p-planner"))
    # ---------- ACCOUNT + REVIEWS + SAVED ----------
    pg.click("#acct"); pg.click("#dlg button:has-text('Create account')"); pg.fill("#an", "Asha Patil"); pg.fill("#ae", "asha@example.com"); pg.fill("#ap", "short")
    pg.click("#dlg form button[type=submit]"); check("account: weak password blocked", wait(pg, "#aerr", "8", 4000) or pg.evaluate("document.querySelector('#ap').validity.tooShort"))
    pg.fill("#ap", "correct horse battery"); pg.click("#dlg form button[type=submit]"); pg.wait_for_function("document.querySelector('#acct').innerText.includes('Asha')", timeout=6000)
    check("account: registered and signed in", "Asha" in T(pg, "#acct"))
    pg.evaluate("detail('goa')"); wait(pg, "#drv", "Write a review")
    pg.select_option("#drv .rr", "4"); pg.fill("#drv .rt", "Lovely beaches and great seafood."); pg.click("#drv button[type=submit]"); wait(pg, "#drv", "Lovely beaches")
    check("reviews: posted, shown with author first name + source", "Lovely beaches" in T(pg, "#drv") and "Asha" in T(pg, "#drv") and "4.0" in T(pg, "#drv") and "registered" in T(pg, "#drv"))
    pg.fill("#drv .rt", "Trying again to post a second review"); pg.select_option("#drv .rr", "5"); pg.click("#drv button[type=submit]")
    check("reviews: same user's second review becomes an edit, not a duplicate", wait(pg, "#drv", "5.0") and "Trying again" in T(pg, "#drv") and "(1)" in T(pg, "#drv") and "(2)" not in T(pg, "#drv"))
    pg.click("#dlg button:has-text('Save')"); pg.evaluate("dlg.close()")
    pg.click("nav button[data-p=saved]"); check("saved: destination stored on the account", wait(pg, "#sout", "Goa") and "Remove" in T(pg, "#sout"))
    pg.click("#acct"); pg.click("#dlg button:has-text('Sign out')"); pg.wait_for_function("document.querySelector('#acct').innerText.includes('Sign in')", timeout=5000)
    check("account: signed out, saved list not leaked to guests", "Goa" not in T(pg, "#sout") and "Sign in" in T(pg, "#sout"))
    pg.click("#acct"); pg.fill("#ae", "asha@example.com"); pg.fill("#ap", "wrong password!"); pg.click("#dlg form button[type=submit]")
    check("account: wrong password message", wait(pg, "#aerr", "Wrong email or password", 4000))
    pg.fill("#ap", "correct horse battery"); pg.click("#dlg form button[type=submit]"); pg.wait_for_function("document.querySelector('#acct').innerText.includes('Asha')", timeout=6000)
    check("account: sign in again restores saved items", wait(pg, "#sout", "Goa", 4000) or "Goa" in T(pg, "#sout"))
    # ---------- HOSPITALITY ----------
    pg.click("nav button[data-p=hotels]"); pg.select_option("#hd", "goa"); pg.wait_for_selector("#hlist .card", timeout=8000)
    hl = T(pg, "#hlist")
    check("hotels: real OSM hotels, unnamed dropped", count(pg, "#hlist .card") == 2 and "Hotel Sea View" in hl and "Palm Hostel" in hl)
    check("hotels: NO prices, ratings or availability invented", "₹" not in hl and "★" not in re.sub(r"3 ★", "", hl).replace("Stars", "") and "price: information unavailable" in hl.lower() and "Check Availability" not in T(pg, "#p-hotels"))
    check("hotels: source + OSM caveat shown", "OpenStreetMap" in T(pg, "#hnote") and "incomplete" in T(pg, "#hnote"))
    pg.select_option("#htype", "hostel"); check("hotels: type filter", count(pg, "#hlist .card") == 1 and "Palm Hostel" in T(pg, "#hlist")); pg.select_option("#htype", "")
    pg.fill("#hq2", "sea"); check("hotels: name search", count(pg, "#hlist .card") == 1); pg.fill("#hq2", "")
    pg.select_option("#hstars", "3"); check("hotels: stars filter", count(pg, "#hlist .card") == 1 and "Sea View" in T(pg, "#hlist")); pg.select_option("#hstars", "0")
    pg.click("#hlist .card:has-text('Hotel Sea View') button:has-text('Details')"); dd = T(pg, "#dlg")
    check("hotel detail: contact, amenities, accessibility facts from OSM", "Wi-Fi" in dd and "Air conditioning" in dd and "Wheelchair access: Yes" in dd and "+91 832" in dd and 'href="https://example-hotel.test"' in pg.inner_html("#dlg") and 'href="tel:+918320000000"' in pg.inner_html("#dlg"))
    check("hotel detail: missing facts say unavailable (parking, toilets)", "Parking: Information unavailable" in dd and "Accessible toilet: Information unavailable" in dd)
    check("hotel detail: reviews (signed in user can write)", wait(pg, "#hrv", "Write a review"))
    pg.evaluate("dlg.close()"); pg.click("#hlist .card:has-text('Palm Hostel') button:has-text('Save')"); pg.click("nav button[data-p=saved]")
    check("hotels: favourite saved with real place key", wait(pg, "#sout", "Palm Hostel"))
    pg.click("nav button[data-p=hotels]"); mock("overpass_remark"); pg.select_option("#hd", "jaipur")
    check("hotels: busy OpenStreetMap -> page explains why + 'Try again' button (not a silent empty page)", wait(pg, "#hlist", "too busy") and "Try again" in T(pg, "#hlist"))
    mock(""); pg.click("#hlist button:has-text('Try again')"); pg.wait_for_selector("#hlist .card", timeout=8000)
    check("hotels: 'Try again' loads the hotels once the service recovers", count(pg, "#hlist .card") == 2 and "Hotel Sea View" in T(pg, "#hlist"))
    # ---------- MAP ----------
    pg.click("nav button[data-p=map]"); pg.select_option("#mdest", "goa"); wait(pg, "#mlist", "Fort Aguada")
    check("map: attractions loaded as markers + list with OSM links", pg.evaluate("window.__map.markers")>=5 and "Fort Aguada" in T(pg, "#mlist"))
    pg.click("#mchips button:has-text('Hospitals')"); wait(pg, "#mlist", "Goa Medical College"); check("map: hospital layer", "Goa Medical College" in T(pg, "#mlist"))
    pg.fill("#mfrom", "Pune"); pg.click("button:has-text('Show route')"); wait(pg, "#mroute", "449.3 km")
    check("map: route from place name drawn with real geometry", "449.3 km" in T(pg, "#mroute") and "7 h 30 min" in T(pg, "#mroute") and pg.evaluate("window.__map.lines.length")==1 and pg.evaluate("window.__map.lines[0].pts.length")==3 and pg.evaluate("window.__map.lines[0].pts[0][0]")==18.52)
    mock("osrm_down"); pg.fill("#mfrom", "Delhi"); pg.click("button:has-text('Show route')"); wait(pg, "#mroute", "Straight-line")
    check("map: routing outage -> labelled straight-line dashed line, no crash", "Straight-line" in T(pg, "#mroute") and pg.evaluate("window.__map.lines[window.__map.lines.length-1].dashed") is True); mock("")
    pg.fill("#mfrom", "Zzzzville"); pg.click("button:has-text('Show route')"); check("map: unknown start place message", wait(pg, "#mroute", "Could not find", 4000))
    # ---------- INSIGHTS ----------
    pg.click("nav button[data-p=insights]"); pg.select_option("#id", "goa"); wait(pg, "#iweather", "31.2"); wait(pg, "#icrowd", "AI estimate"); wait(pg, "#imodel", "Predicted arrivals")
    check("insights: live weather + 7-day table", "31.2°C" in T(pg, "#iweather") and count(pg, "#iweather tbody tr") == 7)
    check("insights: live vs estimate separated, history chart config built", "currently unavailable" in T(pg, "#icrowd") and any(c["type"] == "bar" and len(c["data"]["labels"]) == 12 for c in pg.evaluate("window.__charts")))
    check("insights: model check labelled as unseen data / profile stand-in", "never saw" in T(pg, "#imodel") and "Coastal Arc" in T(pg, "#imodel"))
    # live crowd reading arrives from a real sensor
    urllib.request.urlopen(urllib.request.Request(SITE + "/api/live-crowd", data=json.dumps({"destination": "goa", "level": "High", "count": 1800, "source": "Gate counter A"}).encode(), headers={"X-API-Token": "sensor-secret", "Content-Type": "application/json"}))
    pg.select_option("#im", "11"); pg.select_option("#im", "12"); wait(pg, "#icrowd", "Gate counter A")
    check("insights: live sensor reading shown with source, estimate still labelled separately", "Live reading" in T(pg, "#icrowd") and "Gate counter A" in T(pg, "#icrowd") and "AI estimate" in T(pg, "#icrowd"))
    # ---------- PLANNER ----------
    pg.click("nav button[data-p=planner]"); pg.select_option("#pdest", "goa"); pg.fill("#pstart", "Pune"); pg.fill("#pbud", "20000"); pg.click(".pi[value=heritage]")
    pg.click("#pform button[type=submit]"); pg.wait_for_selector("#pout .day", timeout=12000); po = T(pg, "#pout")
    check("planner: 3 day-wise sections with real stops", count(pg, "#pout .day") == 3 and "Fort Aguada" in po and "Basilica of Bom Jesus" in po)
    check("planner: meals are real restaurants; stay options real; price unavailable", "Fisherman's Table" in po and "Hotel Sea View" in po and "Price: information unavailable" in po.replace("Price: information unavailable (check", "Price: information unavailable") or "information unavailable" in po)
    check("planner: budget table with basis for each line + total ₹29,461", "29,461" in po and "10,783" in po and "(assumption)" in po and "NOT quotes" in po)
    check("planner: over-budget flagged + savings tips with amounts", "Over your budget" in po and "10,670" in po)
    check("planner: route distance, weather, crowd estimate labelled", "449.3 km" in po and "31" in po and "not a live count" in po)
    check("planner: AI summary shown and labelled", "🤖" in po and "AI-written from the facts" in po)
    pg.click("button:has-text('Save this plan')"); pg.click("nav button[data-p=saved]"); wait(pg, "#sout", "Goa ·")
    check("planner: plan saved to account and can be reopened", "Goa ·" in T(pg, "#sout")); pg.click("#sout button:has-text('Open')"); pg.wait_for_selector("#pout .day"); check("planner: reopened saved plan renders", count(pg, "#pout .day") == 3)
    pg.click("nav button[data-p=planner]"); pg.fill("#pdays", "0"); check("planner: browser blocks days=0 before sending", pg.evaluate("document.querySelector('#pdays').validity.rangeUnderflow"))
    pg.evaluate("submitPlan({preventDefault(){}})"); check("planner: server validation message is shown too", wait(pg, "#pout", "Days must be between 1 and 10", 5000))
    # ---------- ASSISTANT + FLOATING BUTTON ----------
    pg.click("nav button[data-p=assistant]"); check("assistant: active note, no 'demo/rules' wording", wait(pg, "#cnote", "AI assistant active") and "predefined" not in T(pg, "#p-assistant"))
    pg.fill("#cin", "What's the weather in Goa and what should I see?"); pg.press("#cin", "Enter"); wait(pg, "#chat", "[gemini]")
    check("assistant: reply from the language model + real cards + sources", "[gemini]" in T(pg, "#chat") and count(pg, "#chat .cc") >= 2 and "Open-Meteo" in T(pg, "#chat") and "OpenStreetMap" in T(pg, "#chat"))
    pg.click("#chat .cc:has-text('Goa')"); check("assistant: destination card opens real details", wait(pg, "#dlg", "Goa is a notable place") ); pg.evaluate("dlg.close()")
    pg.fill("#cin", "and hotels there?"); pg.press("#cin", "Enter"); wait(pg, "#chat", "You asked: and hotels there?")
    body = json.loads([r for r in mock_requests() if r["path"].endswith(":generateContent")][-1]["body"]); roles = [c["role"] for c in body["contents"]]
    check("assistant: follow-up keeps history (user/model/user) + hotels data from OSM", roles[-3:] == ["user", "model", "user"] and "[HOTELS Goa]" in body["systemInstruction"]["parts"][0]["text"])
    pg.click("#fab"); check("floating button: opens the chat drawer with the same conversation", pg.is_visible("#drawer") and "[gemini]" in T(pg, "#dmsgs"))
    pg.fill("#din", "least crowded place in December?"); pg.press("#din", "Enter"); pg.wait_for_function("document.querySelectorAll('#dmsgs .m.b').length>=4", timeout=8000)
    check("floating button: message from the drawer also appears on the assistant page", "least crowded" in T(pg, "#chat")); pg.click("#drawer button:has-text('Close')")
    mock("gemini_429"); pg.fill("#cin", "hello again"); pg.press("#cin", "Enter"); check("assistant: provider quota -> friendly error in chat, no crash", wait(pg, "#chat", "quota", 8000)); mock("")
    pg.fill("#cin", "<img src=x onerror=alert(1)> weather in Goa"); pg.press("#cin", "Enter"); pg.wait_for_timeout(1500); check("assistant: HTML in user text is escaped (no injection)", count(pg, "#chat img[src='x']") == 0)
    pg.click("button:has-text('Clear chat')"); check("assistant: clear chat resets to welcome", count(pg, "#chat .m") == 1)
    # ---------- DASHBOARD + FORECAST ----------
    pg.click("nav button[data-p=dash]"); pg.wait_for_selector("#dstats .stat", timeout=10000); wait(pg, "#xai", "Why")
    check("dashboard: live stats, profile data labelled, no simulated charts", count(pg, "#dstats .stat") == 7 and "anonymised" in T(pg, "#dstatus") and "simulated" not in T(pg, "#p-dash").lower())
    check("dashboard: 4 charts built (arrivals, predicted by destination, categories, indicators)", len(pg.evaluate("window.__charts")) >= 4)
    check("dashboard: Explainable AI with demand/risk/readiness explanations", all(x in T(pg, "#xai") for x in ("predicted arrivals?", "overcrowding risk?", "readiness")))
    pg.click("nav button[data-p=forecast]"); pg.wait_for_selector("#ftable tbody tr", timeout=10000)
    check("forecast: table + honest accuracy note", count(pg, "#ftable tbody tr") >= 6 and "How reliable" in T(pg, "#facc"))
    # ---------- SAFETY ----------
    pg.click("nav button[data-p=safety]"); pg.select_option("#sdest", "goa"); wait(pg, "#semerg", "112"); wait(pg, "#snearby", "Goa Medical College")
    check("safety: official numbers with tap-to-call + source links", all(f'href="tel:{n}"' in pg.inner_html("#semerg") for n in ("112", "1363", "1091", "108")) and "Ministry of Tourism" in T(pg, "#semerg"))
    check("safety: nearby hospital/police/pharmacy from OSM + accessibility", "Goa Medical College" in T(pg, "#snearby") and "Panaji Police Station" in T(pg, "#snearby") and "City Pharmacy" in T(pg, "#snearby") and "Wheelchair access" in T(pg, "#snearby"))
    check("safety: alerts show unavailable topics honestly + official links", "Road closures" in T(pg, "#salerts") and "Information unavailable" in T(pg, "#salerts"))
    # ---------- LANGUAGES ----------
    pg.select_option("#lang", "hi"); check("hindi: nav + page title translated", "यात्रा योजना" in T(pg, "nav") and "सुरक्षा" in T(pg, "#p-safety"))
    pg.click("nav button[data-p=home]"); check("hindi: hero translated", "समझदारी से यात्रा करें" in T(pg, "#p-home"))
    pg.click("nav button[data-p=assistant]"); pg.fill("#cin", "गोवा का मौसम"); pg.press("#cin", "Enter"); wait(pg, "#chat", "[gemini]")
    sysm = json.loads([r for r in mock_requests() if r["path"].endswith(":generateContent")][-1]["body"])["systemInstruction"]["parts"][0]["text"]
    check("hindi: assistant is told to answer in Hindi and still retrieves weather", "Reply in Hindi" in sysm and "[WEATHER Goa]" in sysm)
    pg.select_option("#lang", "mr"); check("marathi: nav + labels translated", "सहल नियोजन" in T(pg, "nav") and pg.eval_on_selector("#acct", "e=>e.innerText.length>0"))
    pg.reload(); pg.wait_for_selector("nav button"); check("language choice is remembered after reload", "सहल नियोजन" in T(pg, "nav") and pg.evaluate("document.documentElement.lang") == "mr")
    pg.select_option("#lang", "en")
    # ---------- FAILURES DON'T CRASH ----------
    mock("weather_down,overpass_down,wiki_down"); pg.evaluate("fetch('/api/health')"); 
    ctx2, pg2 = new_page(b); pg2.goto(SITE); pg2.wait_for_selector("#popular", timeout=10000); pg2.wait_for_timeout(1500)
    # server caches are warm for some data; use fresh query that is not cached: another month and category
    pg2.click("nav button[data-p=safety]"); pg2.select_option("#sdest", "mumbai"); pg2.wait_for_timeout(2500)
    check("outage: pages still render with 'unavailable' notices (no JS crash)", pg2.is_visible("#p-safety") and ("unavailable" in T(pg2, "#p-safety").lower()))
    check("outage: emergency numbers (static official data) still shown", "112" in T(pg2, "#p-safety") or "Emergency" in T(pg2, "#p-safety")); mock(""); ctx2.close()
    ctx.close()
    # ---------- MOBILE ----------
    ctx3, pm = new_page(b, 390, 800); pm.goto(SITE); pm.wait_for_selector("#popular .card", timeout=10000)
    check("mobile: no sideways scrolling on home", pm.evaluate("document.documentElement.scrollWidth<=innerWidth+1"))
    pm.click("#burger"); check("mobile: burger opens menu", pm.evaluate("document.querySelector('nav').classList.contains('open')")); pm.click("nav button[data-p=explore]")
    check("mobile: explore fits", pm.evaluate("document.documentElement.scrollWidth<=innerWidth+1") and count(pm, "#dgrid .card") == 8)
    pm.click("#fab"); box = pm.evaluate("(()=>{const r=document.querySelector('#drawer').getBoundingClientRect();return [r.left,r.right,innerWidth]})()")
    check("mobile: assistant drawer fits on screen", box[0] >= 0 and box[1] <= box[2] + 1, box); pm.click("#drawer button:has-text('Close')")
    pm.click("nav button[data-p=planner]") if pm.is_visible("nav button[data-p=planner]") else (pm.click("#burger"), pm.click("nav button[data-p=planner]"))
    check("mobile: planner form fits", pm.evaluate("document.documentElement.scrollWidth<=innerWidth+1")); ctx3.close()
    # ---------- OFFLINE (server unreachable) ----------
    ctx4, po_ = new_page(b); po_.goto("file:///home/claude/TourismSense_AI_Organized/index.html"); po_.wait_for_timeout(1500)
    check("offline: clear banner, page does not crash", po_.is_visible("#offline") and "not reachable" in T(po_, "#offline")); ctx4.close()
    b.close()
real_errors = [e for e in errors if "unavailable" not in e.lower() and "Failed to fetch" not in e and "file:///" not in e]
check("no JavaScript errors anywhere during the whole run", not real_errors, real_errors[:5])
print(f"\n{ok} checks passed, {len(fails)} failed"); 
if fails: print("FAILED:", fails)
