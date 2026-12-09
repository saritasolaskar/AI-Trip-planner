# TourismSense AI

Smart tourism recommendation and hospitality platform for India. Live weather, real places from
OpenStreetMap, Wikipedia descriptions, an AI travel assistant (Gemini or OpenAI), a trip planner with a
transparent budget, and machine-learning crowd-risk estimates and forecasts.

**The rule of this project: every number says where it comes from.** Real data is labelled with its
source and update time. Anything produced by a model is labelled as an *estimate*. If something cannot be
verified, the site says **"Information unavailable"** instead of inventing it.

---------------------------------------------------------------------------------------------------

## 1. Quick start (VS Code, Windows or Mac/Linux)

1. Install **Python 3.10 or newer** (everything was tested on Python 3.12; 3.9 may work but was not tested). In VS Code choose *File -> Open Folder* and open this folder.
2. Open a terminal (*Terminal -> New Terminal*) and run:

   ```
   py -m venv venv
   source venv/Scripts/activate        # Windows Git Bash.  (PowerShell: venv\Scripts\Activate.ps1 | Mac/Linux: source venv/bin/activate)
   py -m pip install -r requirements.txt
   ```
   (On Mac/Linux use `python3` instead of `py`.)
3. *(Optional but recommended)* turn on the AI assistant: copy `.env.example` to `.env` and add a key
   (section 2). The rest of the website works without any key.
4. Start the website:

   ```
   py api.py
   ```
   The **first start can take 1 to 2 minutes** if your scikit-learn version differs from the one the models were
   saved with: the models are retrained automatically (you will see a message). This happens only once.
5. Open **http://127.0.0.1:5000** in your browser. Always use this address (not by double-clicking `index.html`).
6. Check that every live service works from your computer:

   ```
   py check_apis.py
   ```

Stop the server with `Ctrl + C`. Set `FLASK_DEBUG=1` in `.env` only if you want auto-reload while editing code.

---------------------------------------------------------------------------------------------------

## 2. API keys: what you need and how to get it

| Service | Key needed? | Used for |
|---|---|---|
| Open-Meteo | No | weather, place-name search |
| OpenStreetMap (Overpass) | No | attractions, hotels, hospitals, police, accessibility tags |
| Wikipedia / Wikimedia | No | descriptions and images |
| OSRM | No | driving routes and distances |
| **Gemini** *or* **OpenAI** | **Yes (one of them)** | the AI assistant and the plan summary |

**Gemini (has a free tier; limits change, check Google's page):**
1. Go to https://aistudio.google.com/apikey and sign in with a Google account.
2. Create an API key and copy it.
3. In the project folder copy `.env.example` to `.env` (same folder as `api.py`) and write:
   `GEMINI_API_KEY=paste-your-key-here`

**OpenAI (needs billing credit):**
1. Go to https://platform.openai.com/api-keys, create a key and add some credit under Billing.
2. In `.env` write: `OPENAI_API_KEY=paste-your-key-here`

Restart `py api.py`. If you set both, Gemini is used unless you set `LLM_PROVIDER=openai`.
Model names change often, so by default the app **asks the provider which models your key can use** and tries
them in order. You can force one with `GEMINI_MODEL=` or `OPENAI_MODEL=`.

**Keep your key private.** It lives only in `.env`, which is listed in `.gitignore`. It is never sent to the
browser. Do not email, upload or screenshot `.env`.

Also set `APP_CONTACT=` in `.env` to your email or project name: the free services ask to be told who is calling them.

---------------------------------------------------------------------------------------------------

## 3. What is on each page

| Page | What it does | Real or estimated |
|---|---|---|
| **Home** | popular destinations, live weather for all 8, data sources | real (Wikipedia, Open-Meteo) |
| **Explore** | search, filter, sort; crowd risk for any month | descriptions real; crowd = **AI estimate** |
| **Destination details** | weather, crowd, attractions with opening hours and wheelchair info, alerts, community reviews | real; crowd labelled as estimate |
| **Trip Planner** | day-by-day itinerary from real places, meals from real restaurants, real hotels, route, weather, budget | places real; **budget = estimate from stated assumptions** |
| **Hospitality** | real hotels from OpenStreetMap with contact, amenities and accessibility where recorded | real; **no prices or ratings** (no free source) |
| **Map** | attractions, hotels, restaurants, hospitals, police, pharmacies, stations; route from your city | real |
| **Insights** | live weather, crowd (live reading vs AI estimate shown separately), history, model check | live / estimate, never mixed |
| **AI Assistant** | chat that fetches live data first, then answers; floating button on every page | live data + AI wording |
| **Dashboard** | model outputs, explainable AI (why each prediction) | anonymised dataset profiles + AI model |
| **Forecast** | demand and crowd risk for future months with a likely range | **AI forecast** with measured error |
| **Safety** | official emergency numbers (each with its source), nearby hospitals/police/pharmacies, travel alerts | real |
| **Saved** | saved destinations, hotels and plans (on your account once signed in) | your data |

Languages: **English, Hindi, Marathi** (selector in the header; the choice is remembered; the assistant replies in the chosen language).
Accounts: *Sign in* in the header. You can save and review without an account only on this device; reviews need an account.

---------------------------------------------------------------------------------------------------

## 4. How the data is verified (and what "verified" means here)

* **Destinations** (`data/destinations.json`): 8 curated places with coordinates. `check_apis.py` compares each
  coordinate with Wikipedia's and warns if they are more than 25 km apart.
* **Descriptions and images**: loaded from Wikipedia (text CC BY-SA 4.0; images from Wikimedia Commons). Each shows its credit and a link.
* **Attractions, hotels, hospitals, police, accessibility, opening hours, phone, website**: from **OpenStreetMap
  contributors** through the Overpass API. This is community data: it can be incomplete or out of date, and the
  site says so. Opening hours are shown exactly as tagged. Nothing is shown that OpenStreetMap does not contain.
* **Hotels**: names, location, amenities, contact and accessibility as tagged. **Prices, ratings, availability and
  reviews from booking sites are not available and are never invented.** Only reviews written by registered users of
  this site are shown, labelled with source and date.
* **Emergency numbers** (`data/emergency.json`): taken from the Ministry of Tourism (Incredible India), india.gov.in and
  state government pages. Every number carries a link to the page that lists it.
* **Weather**: Open-Meteo, with the time of the latest reading and when the server last asked. If the service is down the
  last good answer is shown and marked "cached".
* **Travel alerts**: only weather advisories can be derived (from forecast numbers; they are **not** official warnings, and the
  site says so and links to IMD). Road closures, restrictions and public advisories have no reliable free live source and are
  shown as **unavailable** with links to the official sites.
* **Transport**: road distance and time (OSRM). **Train, bus and flight schedules and fares are not connected**; the site says so and links to IRCTC.
* The anonymised **Kaggle dataset** has no real place names (it has types such as "Coastal Arc"). It is used only for history,
  models and forecasts. Each real destination is linked to the closest profile in `data/destinations.json`
  (`dataset_profile`) and **everything derived from it is labelled as an estimate**, never as data about the real place.

Attribution: map data (c) OpenStreetMap contributors (ODbL). Weather by Open-Meteo (free for non-commercial use, attribution required).
The public OSRM server and the public Overpass servers are shared community services: light use only. The planner and map cache
results (weather 30 minutes, places 7 days, Wikipedia 30 days) to stay within fair use.

---------------------------------------------------------------------------------------------------

## 5. The AI assistant (how it avoids making things up)

1. Your question goes to `POST /api/chat` on the Flask server (the browser never sees the key).
2. The server works out which destination you mean (English, Hindi or Marathi names, or the one from earlier in the chat)
   and **fetches live data first**: weather, crowd estimate, and, depending on the question, attractions, hotels,
   restaurants, hospitals, police, routes, emergency numbers.
3. That data is put in front of the model with strict rules: use only this data for live facts, never invent prices, fares, hours,
   ratings or live crowd numbers, label estimates as estimates, ask one short question when information is missing.
4. The reply is shown with **recommendation cards** and **source links** built from the retrieved data, not from the model.

It keeps the last 12 messages for follow-ups, shows a typing indicator, rate-limits itself (20 messages a minute) and shows a clear
message if the key is missing, wrong or out of quota. It cannot book anything or check live availability.

---------------------------------------------------------------------------------------------------

## 6. Machine learning: what was measured

Run `py finalml.py` to retrain (about 1 minute). Training uses 2016-2022; **2023-2025 is never seen in training** and is used for testing.
Inputs that were computed from the answer were removed (data-leakage fix), and the split is by year.

**Overcrowding risk** (Low / Medium / High): 5 algorithms compared with expanding-window validation on 2020, 2021 and 2022.
Extra Trees won (macro-F1 0.60). Typical-weather inputs were tested and **did not help** (0.589 with vs 0.602 without), so they are not used.
Probabilities are calibrated (temperature scaling) and "High" is announced when its probability reaches 0.39, chosen on validation data only.

| Unseen years 2023-2025 (360 rows) | Plain most-likely class | Used by the site (High threshold) |
|---|---|---|
| Accuracy (guessing the most common class: 43%) | 70.6% | 69.4% |
| Macro-F1 | 0.640 | 0.636 |
| High-risk precision / recall / F1 | 0.59 / 0.35 / 0.44 | 0.50 / 0.40 / 0.45 |

The previous version of this project scored 67.5% accuracy and caught 33% of High months at 44% precision. Calibration gave a small gain
(expected calibration error 0.068 -> 0.049). **Honest summary: the model finds about 4 in 10 High-crowd months and is right about half the
time it says High.** The website says this next to the estimates. Confusion matrix: `outputs/overcrowding_confusion_matrix.png`; full numbers: `models/risk_metrics.json`.

**Demand** (arrivals): R2 0.95 on unseen years (the "same month last year" baseline gets 0.92). **Forecast** (Jan 2026 - Dec 2028, backtested from
2022, 2023 and 2024): one destination is off by about 9.8% in the first year ahead, 10.7% in the second and 10.9% in the third (repeating last
year: 10.6%, 10.4%, 11.8%); all destinations together are off by about 2.7%. The shaded range on the Forecast page covers about 80% of past errors.

**Inputs that could not be used:** day of the week (the dataset is monthly), public holidays beyond the dataset's holiday-month flag, and real
visitor counts (the dataset is anonymised and synthetic-looking). **Live crowd:** nothing is "live" unless a real sensor or provider supplies it (section 7).

**Version safety:** the saved models record the scikit-learn version (`models/model_meta.json`). If yours differs, `py api.py` retrains automatically
instead of crashing.

---------------------------------------------------------------------------------------------------

## 7. Connecting real live crowd data

The site never shows a model estimate as a live count. If you have a people-counter, gate sensor or a data provider, set a secret in `.env`:
`LIVE_CROWD_TOKEN=choose-a-long-random-text`, restart, and let the device POST readings:

```
curl -X POST http://127.0.0.1:5000/api/live-crowd -H "X-API-Token: choose-a-long-random-text" -H "Content-Type: application/json" ^
  -d "{\"destination\":\"goa\",\"level\":\"High\",\"count\":1800,\"source\":\"Gate counter A\"}"
```
(`^` is the Windows line break; use `\` on Mac/Linux.) A reading is shown for `LIVE_CROWD_MAX_AGE_MIN` minutes (default 30) with its source and time,
next to (never instead of) the AI estimate. Without a fresh reading the site shows exactly: *"Live crowd data is currently unavailable. Showing an AI-based estimated crowd risk."*

---------------------------------------------------------------------------------------------------

## 8. Trip planner budget: how to read it

The itinerary uses real places, but **prices are not available** from any free source. The budget is built from
adjustable assumptions in `data/assumptions.json` (per-km travel cost by mode, nightly room cost, food, tickets, per style) and every line shows the
numbers it used. It is an **estimate, not a quote or a booking price**. Edit that file to match your own research.
Local travel time assumes 25 km/h and about 1 hour per place (also labelled as assumptions).

---------------------------------------------------------------------------------------------------

## 9. Project layout

```
api.py                  website + ML routes + app setup (start here)
backend/                modules: config (.env), http, cache, weather, places (OpenStreetMap), wiki, routing,
                        llm (Gemini/OpenAI), assistant, planner, safety, db (accounts), routes_*.py
js/ css/ index.html     the website (core, widgets, destinations, hospitality, map, insights, planner, chat, analytics, safety, i18n)
finalml.py              training, evaluation, forecasting, explainability
check_apis.py           live service check
data/                   destinations.json, emergency.json, assumptions.json, Kaggle CSVs (cache and database files are created here)
models/ outputs/        trained models and reports / graphs
tests/                  automated tests and mock services
.env.example            copy to .env and fill in
```

---------------------------------------------------------------------------------------------------

## 10. Testing: what was tested and how

255 automated checks pass (see `tests/`):

| Suite | Checks | What it covers |
|---|---|---|
| `test_services.py` | 37 | weather, places, Wikipedia, geocoding, routing, cache, outage fallback, busy-server handling |
| `test_llm.py` | 16 | Gemini and OpenAI request format, model discovery, key/quota errors |
| `test_api_core.py` | 58 | every route, accounts, saved items, reviews, live crowd, security |
| `test_ai.py` | 50 | assistant grounding (English/Hindi), follow-ups, outages, trip planner and budget maths |
| `ui_test.py` | 87 | the real website in a browser: every page, sign-in, assistant, languages, mobile width, outages, Try again |
| `ui_nokey_test.py` | 7 | the website when no AI key is set (run `py tests/run_mock_site.py --nokey` first) |

**Important limit:** these tests ran against *mock servers that copy each service's documented response format*, because the development
environment had no internet. They prove the code handles those formats, errors and outages. **They do not prove the live services answer the
way the documentation says.** Run `py check_apis.py` on your computer for that. Real map tiles and Chart.js charts were also not drawn
(their scripts load from the internet).

Run them yourself: `py tests/test_services.py` (and the other `test_*.py`). For the browser test:
`py -m pip install -r requirements-dev.txt`, `py -m playwright install chromium`, then in one terminal `py tests/run_mock_site.py` and in another `py tests/ui_test.py`.

---------------------------------------------------------------------------------------------------

## 11. Known limitations

* **8 destinations.** To add one, add an entry to `data/destinations.json` (coordinates, Wikipedia title, dataset profile) and run `py check_apis.py`.
* **No hotel prices, ratings, availability or booking.** No authorised booking provider is connected; the site does not fake one.
* **No train, bus or flight data**, and no road-closure, restriction or advisory feed. These show as unavailable with official links.
* **OpenStreetMap is volunteer data**: opening hours, accessibility and contacts may be missing or old.
* **Crowd:** estimates only unless you connect a sensor. The model misses about 6 in 10 High months. The dataset is anonymised profiles, so estimates describe a destination *type*.
* **Forecast** error is about 10% for one destination; future events are unknown.
* **Hindi and Marathi:** the interface text was written by the AI assistant that built this upgrade and **needs review by a native speaker**. Text that comes from services (Wikipedia
  notes, OpenStreetMap values, server messages) stays in its original language. Marathi word endings are matched for place names but not for every word.
* **Assistant:** it picks live data by keywords and place names, so an unusual phrasing may retrieve less; it then says what is missing. It can still make mistakes. Model names change; see section 2.
* **Public servers** (OSRM demo, Overpass) can be slow or refuse requests; the site falls back to cached data or a clearly labelled straight-line distance.
* **Local use:** Flask's development server on your own computer, not a hardened public deployment.

---------------------------------------------------------------------------------------------------

## 12. Troubleshooting

* **Hospitality (or any list of places) is empty or says "Information unavailable":** the hotels, attractions and hospitals come from the free public
  OpenStreetMap (Overpass) servers, which are often busy. The page now shows the reason and a **Try again** button; wait a few seconds and press it.
  A "busy" answer is never remembered, and a really empty answer is only remembered for 10 minutes. Run `py check_apis.py` to see whether
  Overpass answers from your network (it tests two servers separately). If both fail, check your internet, VPN or firewall.
* **The AI assistant says it is not set up / does not answer:** open the Assistant page: it now prints what it found, for example
  *".env file NOT found at C:\...\.env; Gemini key not detected"*. The file must be named exactly `.env` (not `.env.example`, not `.env.txt`), sit in the same folder as
  `api.py`, and contain `GEMINI_API_KEY=your-key`. **Stop the server (Ctrl+C) and run `py api.py` again after editing it.**
  If the key is detected but answers fail, the chat shows the provider's reason (wrong key, quota used up); `py check_apis.py` tests the key directly.
* **"InconsistentVersionWarning" / model errors:** run `py api.py` once and let it retrain, or run `py finalml.py`.
* **Page says the server is not reachable:** start `py api.py` and open http://127.0.0.1:5000 (not the file).
* **Assistant says it is not set up:** add a key to `.env` (section 2) and restart. `py check_apis.py` tests the key.
* **"quota" / "rate limit" in the assistant:** the provider's free limit or credit is used up; wait or check billing.
* **Port 5000 busy (Mac AirPlay):** change `port=5000` at the bottom of `api.py`.
* **Maps or charts are blank:** they load from the internet (Leaflet, Chart.js); check your connection.
* **A place has no hotels/attractions:** OpenStreetMap may not list any in that radius; the site says so.
* **Reset everything local:** stop the server and delete `data/cache.sqlite` (cache) or `data/tourismsense.db` (accounts and saved items).

Security notes: passwords are stored hashed; sign-in attempts are limited; requests from other websites are refused; `.env`, the database and the secret key are not part of the shared project (see `.gitignore`).
