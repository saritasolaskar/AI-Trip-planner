
"""TourismSense AI - Flask app: website + machine-learning predictions + live-data APIs.

    python api.py          ->  open http://127.0.0.1:5000

Keys and settings live in a private `.env` file (see .env.example).
"""

import itertools
import json
import math
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

import joblib
import numpy as np
import pandas as pd
from flask import Flask, jsonify, request, send_from_directory

from backend import config as C, db, mlutil
from backend import destinations as DEST

BASE_DIR = C.BASE_DIR
MODEL_DIR = C.MODEL_DIR
DATA_DIR = C.DATA_DIR

MONTHS = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"
]


def ensure_models():
    """Check saved ML models and retrain if required."""
    import sklearn

    needed = [
        "demand_model.pkl",
        "infra_model.pkl",
        "risk_model.pkl",
        "feature_columns.pkl",
        "risk_encoder.pkl",
        "season_encoder.pkl",
        "destination_encoder.pkl",
        "type_encoder.pkl",
        "risk_calibration.json",
        "forecast.csv",
        "forecast_backtest.json",
        "explainability.json",
        "risk_metrics.json"
    ]

    why = None

    if not all((MODEL_DIR / f).exists() for f in needed):
        why = "some model files are missing"
    else:
        try:
            saved = json.loads(
                (MODEL_DIR / "model_meta.json").read_text()
            ).get("sklearn")
        except Exception:
            saved = None

        if saved != sklearn.__version__:
            why = (
                f"models were saved with scikit-learn "
                f"{saved or 'unknown'}, but installed version is "
                f"{sklearn.__version__}"
            )

    if why:
        print(
            f"\n[TourismSense] Retraining models because {why}. "
            "This may take 1-2 minutes...\n",
            flush=True
        )

        result = subprocess.run(
            [sys.executable, str(BASE_DIR / "finalml.py")],
            cwd=BASE_DIR,
            env={
                **__import__("os").environ,
                "PYTHONIOENCODING": "utf-8"
            }
        )

        if result.returncode != 0:
            sys.exit(
                "[TourismSense] Training failed. "
                "Check the error messages above."
            )

        print("\n[TourismSense] Models are ready.\n", flush=True)


ensure_models()
db.init()

app = Flask(__name__)
app.secret_key = C.secret_key()

app.config.update(
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_HTTPONLY=True,
    MAX_CONTENT_LENGTH=20 * 1024 * 1024
)


# =========================================================
# SECURITY
# =========================================================

@app.before_request
def block_cross_site_writes():
    """Block cross-site state-changing requests."""

    if (
        request.method in ("POST", "PUT", "PATCH", "DELETE")
        and request.path.startswith("/api/")
        and request.path != "/api/live-crowd"
    ):
        origin = request.headers.get("Origin")

        if origin and urlparse(origin).netloc != request.host:
            return jsonify({
                "error": (
                    "Cross-site requests are not allowed. "
                    "Open the site at its own address."
                )
            }), 403


@app.after_request
def security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "same-origin"

    if request.path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")

    return resp


# =========================================================
# LOAD MACHINE LEARNING MODELS AND DATA
# =========================================================

demand_model = joblib.load(MODEL_DIR / "demand_model.pkl")
infra_model = joblib.load(MODEL_DIR / "infra_model.pkl")
risk_model = joblib.load(MODEL_DIR / "risk_model.pkl")

feature_columns = joblib.load(MODEL_DIR / "feature_columns.pkl")

risk_encoder = joblib.load(MODEL_DIR / "risk_encoder.pkl")
season_encoder = joblib.load(MODEL_DIR / "season_encoder.pkl")
destination_encoder = joblib.load(
    MODEL_DIR / "destination_encoder.pkl"
)
type_encoder = joblib.load(MODEL_DIR / "type_encoder.pkl")

RISK_CAL = json.loads(
    (MODEL_DIR / "risk_calibration.json").read_text()
)

RISK_METRICS = json.loads(
    (MODEL_DIR / "risk_metrics.json").read_text()
)

df = pd.read_csv(DATA_DIR / "tourism_master_dataset.csv")
LATEST_YEAR = int(df["year"].max())


# =========================================================
# FORECAST DATA
# =========================================================

try:
    FORECAST = pd.read_csv(MODEL_DIR / "forecast.csv")

    FORECAST["period"] = (
        pd.PeriodIndex.from_fields(
            year=FORECAST["year"],
            month=FORECAST["month"],
            freq="M"
        )
        if hasattr(pd.PeriodIndex, "from_fields")
        else pd.to_datetime(
            dict(
                year=FORECAST["year"],
                month=FORECAST["month"],
                day=1
            )
        ).dt.to_period("M")
    )

    BACKTEST = json.loads(
        (MODEL_DIR / "forecast_backtest.json").read_text()
    )

except Exception as e:
    print(
        "WARNING: forecast files not loaded:",
        e,
        "- run `python finalml.py`"
    )
    FORECAST, BACKTEST = None, None


# =========================================================
# EXPLAINABILITY DATA
# =========================================================

try:
    EXPLAIN = json.loads(
        (MODEL_DIR / "explainability.json").read_text()
    )

    _bg = df[
        df["year"] <= 2022
    ].dropna(
        subset=["tourist_arrivals_lag_12"]
    ).copy()

    _bg["season_encoded"] = season_encoder.transform(
        _bg["season"]
    )

    _bg["destination_encoded"] = destination_encoder.transform(
        _bg["destination_id"]
    )

    _bg["type_encoded"] = type_encoder.transform(
        _bg["destination_type"]
    )

    BACKGROUND = _bg.sample(
        min(100, len(_bg)),
        random_state=42
    ).reset_index(drop=True)

    TRAIN_MEANS = df[
        df["year"] <= 2022
    ][feature_columns["infra"]].mean()

except Exception as e:
    print(
        "WARNING: explainability not loaded:",
        e,
        "- run `python finalml.py`"
    )
    EXPLAIN = BACKGROUND = TRAIN_MEANS = None


# Each real destination is linked to an anonymised dataset profile.
SITE_TO_DATASET = {
    d["id"]: d["dataset_profile"]
    for d in DEST.all_destinations()
}


# =========================================================
# MACHINE LEARNING PREDICTION
# =========================================================

def predict_row(row):
    """Run the demand, risk and infrastructure models."""

    r = row.copy()

    r["season_encoded"] = season_encoder.transform(
        [r["season"]]
    )[0]

    r["destination_encoded"] = destination_encoder.transform(
        [r["destination_id"]]
    )[0]

    r["type_encoded"] = type_encoder.transform(
        [r["destination_type"]]
    )[0]

    def frame(cols):
        return pd.DataFrame([r])[cols].astype(float)

    X_demand, X_risk, X_infra = (
        frame(feature_columns[k])
        for k in ("demand", "risk", "infra")
    )

    probs = mlutil.calibrate(
        risk_model.predict_proba(X_risk),
        RISK_CAL["temperature"]
    )

    classes = RISK_CAL["classes"]

    level = classes[
        int(
            mlutil.decide(
                probs,
                classes,
                RISK_CAL["high_threshold"]
            )[0]
        )
    ]

    return {
        "predicted_arrivals": round(
            float(demand_model.predict(X_demand)[0])
        ),
        "readiness_score": round(
            float(infra_model.predict(X_infra)[0]), 1
        ),
        "risk_level": level,
        "risk_probabilities": {
            c: round(float(p), 3)
            for c, p in zip(classes, probs[0])
        }
    }


def group_shapley(predict_fn, x, background, groups):
    """Calculate grouped Shapley values."""

    names = list(groups)
    g = len(names)

    masks = list(itertools.product([0, 1], repeat=g))
    frames = []

    for m in masks:
        b = background.copy()

        for k, on in enumerate(m):
            if on:
                for c in groups[names[k]]:
                    b[c] = x[c]

        frames.append(b)

    preds = predict_fn(
        pd.concat(frames, ignore_index=True)
    ).reshape(
        len(masks),
        len(background)
    ).mean(axis=1)

    v = dict(zip(masks, preds))
    phi = {}

    for k in range(g):
        total = 0.0

        for m in masks:
            if m[k] == 0:
                s_ = sum(m)

                w = (
                    math.factorial(s_)
                    * math.factorial(g - s_ - 1)
                    / math.factorial(g)
                )

                m1 = m[:k] + (1,) + m[k + 1:]
                total += w * (v[m1] - v[m])

        phi[names[k]] = total

    return (
        phi,
        float(v[(0,) * g]),
        float(v[(1,) * g])
    )


def label(p):
    return f"{MONTHS[p.month - 1]} {p.year}"


def next_year_for(month):
    now = pd.Timestamp.now()
    return now.year if month >= now.month else now.year + 1


def forecast_row(site_id, year, month):
    if FORECAST is None or site_id not in SITE_TO_DATASET:
        return None

    r = FORECAST[
        (FORECAST["destination_name"] == SITE_TO_DATASET[site_id])
        & (FORECAST["year"] == year)
        & (FORECAST["month"] == month)
    ]

    return r.iloc[0] if len(r) else None


def latest_row(site_id, month):
    name = SITE_TO_DATASET.get(site_id)

    if name is None:
        return None

    rows = df[
        (df["destination_name"] == name)
        & (df["month"] == month)
    ]

    return rows.sort_values("year").iloc[-1] if len(rows) else None


# =========================================================
# WEBSITE ROUTES
# =========================================================

@app.route("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


# NEW: SEPARATE ADMIN DASHBOARD PAGE
@app.route("/admin")
def admin_page():
    return send_from_directory(BASE_DIR, "admin.html")


@app.route("/css/<path:f>")
def css(f):
    return send_from_directory(BASE_DIR / "css", f)


@app.route("/js/<path:f>")
def js(f):
    return send_from_directory(BASE_DIR / "js", f)


# =========================================================
# HEALTH AND STATUS
# =========================================================

@app.route("/api/health")
def health():
    from backend import llm

    return jsonify({
        "status": "ok",
        "models_loaded": True,
        "trained_on_years": "2016-2022",
        "forecast_available": FORECAST is not None,
        "explainability_available": EXPLAIN is not None,
        "latest_data_year": LATEST_YEAR,
        "chat_available": llm.configured(),
        "chat_provider": llm.provider()
    })


@app.route("/api/status")
def status():
    from backend import llm

    return jsonify({
        "env": {
            "file_found": (C.BASE_DIR / ".env").exists(),
            "path": str(C.BASE_DIR / ".env"),
            "gemini_key_detected": bool(C.GEMINI_API_KEY),
            "openai_key_detected": bool(C.OPENAI_API_KEY),
            "provider_setting": C.LLM_PROVIDER
        },
        "ai_assistant": {
            "configured": llm.configured(),
            "provider": llm.provider(),
            "how_to_enable": (
                None if llm.configured()
                else "Add GEMINI_API_KEY or OPENAI_API_KEY to .env and restart."
            )
        },
        "live_crowd_ingestion": bool(C.LIVE_CROWD_TOKEN),
        "live_crowd_note": (
            "Live crowd data appears only when a sensor or provider "
            "posts readings. Otherwise an AI estimate is shown."
        ),
        "models": {
            "risk_model": RISK_CAL["model"],
            "trained_on": "2016-2022 (tested on 2023-2025)"
        },
        "data_sources": {
            "weather": "Open-Meteo",
            "places_and_hotels": "OpenStreetMap via Overpass",
            "descriptions_images": "Wikipedia / Wikimedia Commons",
            "routing": "OSRM on OpenStreetMap",
            "crowd_history_and_models": (
                "Kaggle tourism dataset (anonymised profiles)"
            )
        }
    })


# =========================================================
# CROWD ESTIMATION
# =========================================================


def crowd_estimate(site_id, month):
    row = latest_row(site_id, month)

    if row is None:
        return None

    # Get infrastructure readiness from the existing ML model.
    # This uses the latest historical dataset profile for this month.
    model_result = predict_row(row)

    readiness_score = round(
        max(0, min(100, float(model_result["readiness_score"]))),
        1
    )

    infrastructure = {
        "readiness_score": readiness_score,
        "status": (
            "Good" if readiness_score >= 75
            else "Moderate" if readiness_score >= 50
            else "Needs Improvement"
        ),
        "note": (
            "Estimated using six infrastructure indicators from "
            "the available historical destination dataset profile. "
            "This is not a live infrastructure inspection."
        )
    }

    fr = forecast_row(
        site_id,
        next_year_for(month),
        month
    )

    if fr is not None:
        probs = {
            "High": float(fr["p_high"]),
            "Low": float(fr["p_low"]),
            "Medium": float(fr["p_medium"])
        }

        level = fr["risk_level"]
        arrivals = int(fr["predicted_arrivals"])
        period = label(fr["period"])
        source = "forecast"

    else:
        probs = model_result["risk_probabilities"]
        level = model_result["risk_level"]
        arrivals = model_result["predicted_arrivals"]

        period = f"{MONTHS[month - 1]} {int(row['year'])}"
        source = "latest-data"

    return {
        "risk_level": level,
        "probabilities": {
            k: round(v, 3)
            for k, v in probs.items()
        },
        "confidence": round(probs[level], 3),
        "predicted_arrivals": arrivals,
        "period": period,
        "source": source,
        "profile": {
            "name": row["destination_name"],
            "type": row["destination_type"]
        },
        "infrastructure": infrastructure
    }

@app.route("/api/crowd")
def crowd():
    d = DEST.get(request.args.get("destination", ""))

    if not d:
        return jsonify({"error": "Unknown destination."}), 404

    try:
        month = int(
            request.args.get(
                "month",
                pd.Timestamp.now().month
            )
        )
    except ValueError:
        return jsonify({"error": "month must be 1-12"}), 400

    if not 1 <= month <= 12:
        return jsonify({"error": "month must be 1-12"}), 400

    est = crowd_estimate(d["id"], month)

    live = db.latest_live_crowd(
        f"dest:{d['id']}",
        C.LIVE_CROWD_MAX_AGE_MIN
    )

    prof = df[
        df["destination_name"] == SITE_TO_DATASET[d["id"]]
    ]

    by_month = prof.groupby("month").agg(
        avg=("tourist_arrivals", "mean"),
        high=(
            "overcrowding_risk_level",
            lambda x: float((x == "High").mean())
        )
    )

    yearly = prof.groupby("year")["tourist_arrivals"].sum()

    m3 = prof[
        (prof["month"] == month)
        & (prof["year"] > LATEST_YEAR - 3)
    ]

    hi = RISK_METRICS["with_threshold"]["per_class"]["High"]

    return jsonify({
        "destination": d["id"],
        "month": month,
        "live_available": live is not None,
        "live": live,
        "message": (
            None if live
            else "Live crowd data is currently unavailable. Showing an AI-based estimated crowd risk."
        ),
        "estimate": est,
        "estimate_note": (
            f"Estimated by an AI model from the historical profile of a "
            f"'{est['profile']['type']}' destination in the project dataset "
            f"({est['profile']['name']}). It is not a count of people in {d['name']}."
        ),
        "history": {
            "basis": "anonymised dataset profile, all years",
            "months": MONTHS,
            "avg_arrivals": [
                round(float(by_month.loc[m, "avg"]))
                for m in range(1, 13)
            ],
            "high_risk_share": [
                round(float(by_month.loc[m, "high"]), 2)
                for m in range(1, 13)
            ],
            "years": [int(y) for y in yearly.index],
            "yearly_arrivals": [
                int(v) for v in yearly.values
            ]
        },
        "profile_facts": {
            "hotel_rooms": int(m3["available_hotel_rooms"].iloc[-1]),
            "typical_occupancy_pct": round(
                float(m3["hotel_occupancy_rate"].mean()), 1
            ),
            "avg_stay_days": round(
                float(m3["average_stay_days"].mean()), 1
            ),
            "note": (
                "From the anonymised dataset profile. "
                "Treat as a rough estimate, not data about this destination."
            )
        },
        "model": {
            "name": RISK_CAL["model"],
            "tested_on": RISK_METRICS["test_years"],
            "accuracy": RISK_METRICS["with_threshold"]["accuracy"],
            "high_precision": hi["precision"],
            "high_recall": hi["recall"],
            "calibration_error": (
                RISK_METRICS["calibration"]["ece_calibrated"]
            ),
            "note": (
                "The model finds a High-crowd month about 4 times in 10 "
                "and is right about half the time it says High. "
                "Confidence is calibrated on past years."
            )
        }
    })


# =========================================================
# PREDICTION API
# =========================================================

@app.route("/api/predict")
def predict():
    site_id = request.args.get("destination", "")

    try:
        month = int(
            request.args.get(
                "month",
                pd.Timestamp.now().month
            )
        )
    except ValueError:
        return jsonify({"error": "month must be 1-12"}), 400

    if not 1 <= month <= 12:
        return jsonify({"error": "month must be 1-12"}), 400

    row = latest_row(site_id, month)

    if row is None:
        return jsonify({
            "error": f"unknown destination '{site_id}'",
            "valid": sorted(SITE_TO_DATASET)
        }), 404

    try:
        res = predict_row(row)

    except Exception as e:
        app.logger.exception("Prediction failed")
        return jsonify({"error": str(e)}), 500

    res.update({
        "destination": site_id,
        "dataset_destination": row["destination_name"],
        "month": month,
        "based_on_year": int(row["year"]),
        "actual_arrivals": int(row["tourist_arrivals"]),
        "actual_readiness": float(
            row["infrastructure_readiness_score"]
        ),
        "actual_risk_level": str(
            row["overcrowding_risk_level"]
        ),
        "sustainability_score": float(
            row["sustainability_score"]
        ),
        "water_availability_index": float(
            row["water_availability_index"]
        ),
        "air_quality_index": float(
            row["air_quality_index"]
        ),
        "avg_temperature_c": float(
            row["avg_temperature_c"]
        ),
        "rainfall_mm": float(row["rainfall_mm"])
    })

    return jsonify(res)


# =========================================================
# EXPLORE API
# =========================================================

_explore_cache = {}


@app.route("/api/explore")
def explore():
    try:
        month = int(
            request.args.get(
                "month",
                pd.Timestamp.now().month
            )
        )
    except ValueError:
        return jsonify({"error": "month must be 1-12"}), 400

    if not 1 <= month <= 12:
        return jsonify({"error": "month must be 1-12"}), 400

    if month in _explore_cache:
        return jsonify(_explore_cache[month])

    out = []

    for site_id, name in SITE_TO_DATASET.items():
        row = latest_row(site_id, month)

        if row is None:
            continue

        fr = forecast_row(
            site_id,
            next_year_for(month),
            month
        )

        if fr is not None:
            p = {
                "risk_level": fr["risk_level"],
                "predicted_arrivals": int(
                    fr["predicted_arrivals"]
                ),
                "risk_probabilities": {
                    "High": fr["p_high"],
                    "Low": fr["p_low"],
                    "Medium": fr["p_medium"]
                }
            }

            period = label(fr["period"])
            source = "forecast"

        else:
            p = predict_row(row)
            period = f"{MONTHS[month - 1]} {int(row['year'])}"
            source = "latest-data"

        probs = p["risk_probabilities"]

        out.append({
            "destination": site_id,
            "month": month,
            "period": period,
            "source": source,
            "risk_level": p["risk_level"],
            "crowd_index": round(
                50 * probs.get("Medium", 0)
                + 100 * probs.get("High", 0)
            ),
            "predicted_arrivals": p["predicted_arrivals"],
            "profile": {
                "name": name,
                "type": row["destination_type"]
            },
            "based_on_year": LATEST_YEAR
        })

    result = {
        "month": month,
        "destinations": out
    }

    _explore_cache[month] = result
    return jsonify(result)


# =========================================================
# FORECAST API
# =========================================================

@app.route("/api/forecast")
def forecast():
    if FORECAST is None:
        return jsonify({
            "error": "Forecast not available. Run `python finalml.py` first."
        }), 503

    site_id = request.args.get("destination", "all")

    try:
        months = max(
            1,
            min(36, int(request.args.get("months", 12)))
        )
    except ValueError:
        return jsonify({"error": "months must be a number"}), 400

    ids = (
        list(SITE_TO_DATASET)
        if site_id == "all"
        else [site_id]
    )

    if any(i not in SITE_TO_DATASET for i in ids):
        return jsonify({
            "error": f"unknown destination '{site_id}'",
            "valid": sorted(SITE_TO_DATASET)
        }), 404

    names = [
        SITE_TO_DATASET[i]
        for i in ids
    ]

    F = FORECAST[
        FORECAST["destination_name"].isin(names)
    ]

    periods = sorted(F["period"].unique())

    start = pd.Period(pd.Timestamp.now(), "M") + 1

    upcoming = [
        p for p in periods
        if p >= start
    ]

    note = None

    if len(upcoming) < months:
        upcoming = periods[-months:]
        note = (
            "Today is at or past the end of the forecast window, "
            "so the last months of the window are shown."
        )
    else:
        upcoming = upcoming[:months]

    shown = [
        p for p in periods
        if p <= upcoming[-1]
    ]

    by_ya = BACKTEST["by_year_ahead"]
    rows = []

    for p in shown:
        g = F[F["period"] == p]
        ya = int(g["year_ahead"].iloc[0])

        q = by_ya[
            str(min(ya, max(int(k) for k in by_ya)))
        ]

        entry = {
            "label": label(p),
            "year": p.year,
            "month": p.month,
            "year_ahead": ya,
            "upcoming": p in upcoming
        }

        if len(ids) == 1:
            r = g.iloc[0]

            entry.update({
                "predicted_arrivals": int(
                    r["predicted_arrivals"]
                ),
                "low": int(r["low"]),
                "high": int(r["high"]),
                "risk_level": r["risk_level"],
                "risk_probabilities": {
                    "High": float(r["p_high"]),
                    "Low": float(r["p_low"]),
                    "Medium": float(r["p_medium"])
                }
            })

        else:
            tot = int(g["predicted_arrivals"].sum())

            entry.update({
                "predicted_arrivals": tot,
                "low": round(tot * (1 - q["q80_total"])),
                "high": round(tot * (1 + q["q80_total"])),
                "risk_level": None,
                "high_risk_destinations": int(
                    (g["risk_level"] == "High").sum()
                ),
                "destination_count": int(len(g))
            })

        rows.append(entry)

    up = [
        r for r in rows
        if r["upcoming"]
    ]

    summary = {
        "total": sum(
            r["predicted_arrivals"]
            for r in up
        ),
        "peak": max(
            up,
            key=lambda r: r["predicted_arrivals"]
        ),
        "quietest": min(
            up,
            key=lambda r: r["predicted_arrivals"]
        )
    }

    if len(ids) == 1:
        summary["high_risk_months"] = [
            r["label"]
            for r in up
            if r["risk_level"] == "High"
        ]

    else:
        worst = max(
            up,
            key=lambda r: r["high_risk_destinations"]
        )

        summary["most_high_risk"] = {
            "label": worst["label"],
            "count": worst["high_risk_destinations"],
            "of": worst["destination_count"]
        }

    h = df[
        df["destination_name"].isin(names)
    ].groupby(
        ["year", "month"]
    )["tourist_arrivals"].sum().reset_index().tail(24)

    return jsonify({
        "destination": site_id,
        "dataset_destination": (
            names[0]
            if len(ids) == 1
            else "all mapped destinations"
        ),
        "data_ends": BACKTEST["data_ends"],
        "note": note,
        "history": {
            "labels": [
                f"{MONTHS[m - 1]} {y}"
                for y, m in zip(h["year"], h["month"])
            ],
            "values": [
                int(v)
                for v in h["tourist_arrivals"]
            ]
        },
        "forecast": rows,
        "summary": summary,
        "accuracy": by_ya
    })


# =========================================================
# EXPLAINABILITY API
# =========================================================

_explain_cache = {}


@app.route("/api/explain")
def explain():
    if EXPLAIN is None:
        return jsonify({
            "error": "Explainability not available. Run `python finalml.py` first."
        }), 503

    site_id = request.args.get("destination", "")

    try:
        month = int(request.args.get("month", 12))
    except ValueError:
        return jsonify({"error": "month must be 1-12"}), 400

    if not 1 <= month <= 12:
        return jsonify({"error": "month must be 1-12"}), 400

    row = latest_row(site_id, month)

    if row is None:
        return jsonify({
            "error": f"unknown destination '{site_id}'",
            "valid": sorted(SITE_TO_DATASET)
        }), 404

    key = (site_id, month)

    if key in _explain_cache:
        return jsonify(_explain_cache[key])

    r = row.copy()

    r["season_encoded"] = season_encoder.transform(
        [r["season"]]
    )[0]

    r["destination_encoded"] = destination_encoder.transform(
        [r["destination_id"]]
    )[0]

    r["type_encoded"] = type_encoder.transform(
        [r["destination_type"]]
    )[0]

    groups = EXPLAIN["groups"]
    yr = int(row["year"])

    details = {
        "Destination & capacity": (
            f"{int(row['available_hotel_rooms']):,} hotel rooms "
            f"in the {row['destination_name']} profile"
        ),
        "Same month last year": (
            f"{int(row['tourist_arrivals_lag_12']):,} arrivals "
            f"in {MONTHS[month - 1]} {yr - 1}"
        ),
        "Recent months": (
            f"{int(row['tourist_arrivals_lag_1']):,} arrivals "
            "in the previous month"
        ),
        "Month & season": (
            f"{MONTHS[month - 1]}, {row['season']} season"
            + (
                ", holiday month"
                if row["is_holiday_month"]
                else ""
            )
        ),
        "Events & festivals": (
            f"{int(row['major_event_count'])} major event(s)"
            + (
                ", festival"
                if row["major_festival_flag"]
                else ""
            )
        ),
        "Long-term trend (year)": f"data year {yr}"
    }

    def contributions(phi, scale=1.0):
        return sorted(
            (
                {
                    "factor": k,
                    "effect": v * scale,
                    "detail": details[k]
                }
                for k, v in phi.items()
            ),
            key=lambda c: -abs(c["effect"])
        )

    dcols = feature_columns["demand"]
    rcols = feature_columns["risk"]
    icols = feature_columns["infra"]

    phi_d, avg_d, pred_d = group_shapley(
        lambda B: demand_model.predict(B[dcols]),
        r,
        BACKGROUND,
        groups
    )

    X_risk = pd.DataFrame([r])[rcols].astype(float)

    cal_probs = lambda B: mlutil.calibrate(
        risk_model.predict_proba(B[rcols]),
        RISK_CAL["temperature"]
    )

    ci = int(
        mlutil.decide(
            cal_probs(X_risk),
            RISK_CAL["classes"],
            RISK_CAL["high_threshold"]
        )[0]
    )

    phi_r, avg_r, pred_r = group_shapley(
        lambda B: cal_probs(B)[:, ci],
        r,
        BACKGROUND,
        groups
    )

    level = RISK_CAL["classes"][ci]

    reg = infra_model.named_steps["regressor"]

    names = {
        i["feature"]: i["name"]
        for i in EXPLAIN["readiness"]["indicators"]
    }

    inds = []

    for f, w in zip(icols, reg.coef_):
        inds.append({
            "name": names[f],
            "value": round(float(r[f]), 1),
            "typical": round(float(TRAIN_MEANS[f]), 1),
            "weight": round(float(w), 4),
            "effect": round(
                float(w * (r[f] - TRAIN_MEANS[f])), 2
            )
        })

    inds.sort(
        key=lambda i: -abs(i["effect"])
    )

    typical_score = float(
        infra_model.predict(
            pd.DataFrame([TRAIN_MEANS])[icols]
        )[0]
    )

    score = float(
        infra_model.predict(
            pd.DataFrame([r])[icols].astype(float)
        )[0]
    )

    out = {
        "destination": site_id,
        "dataset_destination": row["destination_name"],
        "month": month,
        "period": f"{MONTHS[month - 1]} {yr}",
        "based_on_year": yr,
        "demand": {
            "prediction": round(pred_d),
            "average": round(avg_d),
            "actual": int(row["tourist_arrivals"]),
            "contributions": contributions(phi_d)
        },
        "risk": {
            "level": level,
            "probability": round(pred_r, 3),
            "average_probability": round(avg_r, 3),
            "contributions": contributions(phi_r)
        },
        "readiness": {
            "score": round(score, 1),
            "typical": round(typical_score, 1),
            "indicators": inds
        },
        "global": {
            "test_years": EXPLAIN["test_years"],
            "demand": EXPLAIN["demand"],
            "risk": EXPLAIN["risk"]
        }
    }

    _explain_cache[key] = out
    return jsonify(out)


# =========================================================
# EXISTING TOURISM DASHBOARD API
# =========================================================

@app.route("/api/dashboard")
def dashboard():
    site_id = request.args.get("destination", "all")

    try:
        n = max(
            1,
            min(12, int(request.args.get("months", 12)))
        )
    except ValueError:
        return jsonify({"error": "months must be a number"}), 400

    ids = (
        list(SITE_TO_DATASET)
        if site_id == "all"
        else [site_id]
    )

    if any(i not in SITE_TO_DATASET for i in ids):
        return jsonify({
            "error": f"unknown destination '{site_id}'"
        }), 404

    months = list(range(12 - n + 1, 13))

    names = [
        SITE_TO_DATASET[i]
        for i in ids
    ]

    sub = df[
        (df["year"] == LATEST_YEAR)
        & (df["destination_name"].isin(names))
    ]

    series = sub.groupby("month")["tourist_arrivals"].sum()

    labels = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"
    ]

    per_dest = []

    for i in ids:
        row = latest_row(i, months[-1])

        if row is None:
            continue

        p = predict_row(row)

        p["destination"] = i
        p["sustainability_score"] = float(
            row["sustainability_score"]
        )
        p["healthcare_capacity"] = float(
            row["healthcare_capacity"]
        )
        p["transport_reliability_score"] = float(
            row["transport_reliability_score"]
        )
        p["available_hotel_rooms"] = int(
            row["available_hotel_rooms"]
        )

        per_dest.append(p)

    return jsonify({
        "year": LATEST_YEAR,
        "months": [
            labels[m - 1]
            for m in months
        ],
        "arrivals": [
            int(series.get(m, 0))
            for m in months
        ],
        "per_destination": per_dest
    })


# =========================================================
# REGISTER BLUEPRINTS
# =========================================================

from backend import (
    routes_ai,
    routes_data,
    routes_user,
    routes_admin,
    routes_hidden_gems
)
routes_ai.init({
    "crowd": crowd_estimate,
    "live": lambda dest_id: db.latest_live_crowd(
        f"dest:{dest_id}",
        C.LIVE_CROWD_MAX_AGE_MIN
    )
})

app.register_blueprint(routes_data.bp)
app.register_blueprint(routes_user.bp)
app.register_blueprint(routes_ai.bp)

# NEW: ADMIN-ONLY API ROUTES
app.register_blueprint(routes_admin.bp)
app.register_blueprint(routes_hidden_gems.bp)

# =========================================================
# START FLASK SERVER
# =========================================================

if __name__ == "__main__":
    import os

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=os.environ.get("FLASK_DEBUG") == "1"
    )
