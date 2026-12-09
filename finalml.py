# -*- coding: utf-8 -*-
"""
TourismSense AI - Leak-free Machine Learning Pipeline
=====================================================
Models
  1. Tourism Demand   (RandomForestRegressor)      -> tourist_arrivals
  2. Infra Readiness  (LinearRegression)           -> infrastructure_readiness_score
  3. Overcrowding Risk (best of 5 algorithms by year-wise validation, calibrated,
     with a tuned High-risk threshold) -> overcrowding_risk_level

What changed compared with the first version (data-leakage fixes)
  * Removed inputs that are computed FROM the target, which made the old
    scores look unrealistically good:
      - domestic_tourists / international_tourists  (they add up to arrivals)
      - tourism_revenue, hotel_occupancy_rate, average_room_price,
        average_stay_days, average_daily_spending   (same-month outcomes)
      - capacity_gap                                  (derived from arrivals)
  * Added destination identity (the old models never knew which place a
    row belonged to).
  * Train/test split is now by YEAR (train <= 2022, test 2023-2025).
    Before, the file was sorted by destination, so the "chronological" split
    trained on 8 destinations and tested on the other 2.
  * Readiness is an exact weighted sum of 6 indicator scores, so it is
    modelled from exactly those 6 indicators and reported honestly.
  * Demand and risk only use information known BEFORE the month starts
    (calendar, destination, capacity, past arrivals) - no same-month weather.

Explainability (new)
  * models/explainability.json stores how much each group of inputs matters:
    "permutation importance" = how much accuracy is lost on UNSEEN years when
    that group of inputs is scrambled (plus the models' built-in importance).
  * The API uses it, and computes per-prediction explanations, for the
    dashboard's Explainable AI box.

Forecasting (new)
  * Demand and risk are forecast month by month into the future (Jan 2026 -
    Dec 2028). Each forecast month feeds the next one (recursive forecasting).
  * Future calendar/event values are the typical values for that destination
    and month, because future events are not known.
  * The method is backtested on the past (forecast 2023-2025 from earlier
    data) and compared with "same month last year". The typical error is
    used to draw a likely range around every forecast.
  * Output: models/forecast.csv and models/forecast_backtest.json

Run from anywhere:  python finalml.py
"""

import sys
import json
import warnings
warnings.filterwarnings("ignore")
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
import joblib
import platform
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backend import mlutil

from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.ensemble import (RandomForestRegressor, RandomForestClassifier, ExtraTreesClassifier,
                              GradientBoostingClassifier, HistGradientBoostingClassifier)
from sklearn.metrics import (
    mean_absolute_error, mean_squared_error, r2_score,
    accuracy_score, classification_report, confusion_matrix, f1_score,
    precision_recall_fscore_support, log_loss,
)

# ==========================================
# 0. CONFIGURATION
# ==========================================
BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
OUTPUTS_DIR = BASE_DIR / "outputs"
DATA_DIR = BASE_DIR / "data"
MODELS_DIR.mkdir(exist_ok=True)
OUTPUTS_DIR.mkdir(exist_ok=True)

SPLIT_YEAR = 2022   # train: year <= 2022, test: year > 2022
FORECAST_STEPS = 36  # months to forecast after the last month of data

CALENDAR = ["year", "month", "season_encoded", "is_holiday_month",
            "major_event_count", "major_festival_flag", "event_impact_score",
            "destination_encoded", "type_encoded"]
CAPACITY = ["available_hotel_rooms", "accommodation_capacity", "transport_capacity",
            "public_transport_capacity", "total_infrastructure_capacity",
            "waste_management_capacity", "water_supply_capacity", "healthcare_capacity"]
HISTORY = ["tourist_arrivals_lag_1", "tourist_arrivals_lag_2", "tourist_arrivals_lag_3",
           "tourist_arrivals_lag_12", "tourist_arrivals_rolling_mean_3"]
READINESS_INDICATORS = ["emergency_service_score", "cleanliness_score", "sustainability_score",
                        "transport_reliability_score", "road_accessibility_score",
                        "water_availability_index"]

FEATURES = {
    "demand": CALENDAR + CAPACITY + HISTORY,
    "risk": CALENDAR + CAPACITY + HISTORY,
    "infra": READINESS_INDICATORS,
}

# Columns that are derived from a target or are same-month outcomes.
LEAKY_COLUMNS = {
    "tourist_arrivals", "domestic_tourists", "international_tourists", "tourism_revenue",
    "hotel_occupancy_rate", "average_room_price", "average_stay_days",
    "average_daily_spending", "capacity_gap", "infrastructure_readiness_score",
    "infrastructure_readiness_level", "overcrowding_risk_level", "sustainability_risk_level",
}

print("=" * 60)
print("TOURISMSENSE AI - LEAK-FREE TRAINING PIPELINE")
print("=" * 60)


# ==========================================
# 1. DATA LOADING
# ==========================================
def load_actual_datasets():
    master_path = DATA_DIR / "tourism_master_dataset.csv"
    if not master_path.exists():
        print(f"\n[ERROR] Missing dataset: {master_path}")
        sys.exit(1)
    df_master = pd.read_csv(master_path)
    print(f"[INFO] Master dataset loaded: {df_master.shape[0]} rows, {df_master.shape[1]} columns")
    return df_master


# ==========================================
# 2. PREPROCESSING
# ==========================================
def preprocess_data(df_master):
    print("\n[INFO] Preprocessing and encoding...")
    df = df_master.sort_values(["destination_id", "year", "month"]).reset_index(drop=True)
    df["t"] = pd.to_datetime(dict(year=df["year"], month=df["month"], day=1)).dt.to_period("M")

    for enc_name, col in [("season", "season"), ("destination", "destination_id"),
                          ("type", "destination_type")]:
        le = LabelEncoder()
        df[f"{enc_name}_encoded"] = le.fit_transform(df[col].astype(str))
        joblib.dump(le, MODELS_DIR / f"{enc_name}_encoder.pkl")

    risk_le = LabelEncoder()
    df["overcrowding_encoded"] = risk_le.fit_transform(df["overcrowding_risk_level"].astype(str))
    joblib.dump(risk_le, MODELS_DIR / "risk_encoder.pkl")
    print("[VERIFICATION] Risk classes:", {i: c for i, c in enumerate(risk_le.classes_)})

    # Leakage guard: fail loudly if a forbidden column sneaks into a feature list.
    for model_name, cols in FEATURES.items():
        bad = set(cols) & LEAKY_COLUMNS
        assert not bad, f"Leaky columns in '{model_name}' features: {bad}"
    joblib.dump(FEATURES, MODELS_DIR / "feature_columns.pkl")

    print(f"[SUCCESS] Features -> demand: {len(FEATURES['demand'])}, "
          f"risk: {len(FEATURES['risk'])}, readiness: {len(FEATURES['infra'])}")
    return df, risk_le


# ==========================================
# 3. TRAINING & EVALUATION
# ==========================================

# ==========================================
# 2b. OVERCROWDING-RISK MODEL: compare, calibrate, tune
# ==========================================
CV_VALIDATION_YEARS = (2020, 2021, 2022)   # expanding window: train on earlier years, validate on the next
RISK_CONFIG = {}                            # filled by train_risk_model: name, temperature, high_threshold, classes


def _pipe(est, scale=False):
    steps = [("imputer", SimpleImputer(strategy="median"))]
    if scale:
        steps.append(("scaler", StandardScaler()))
    steps.append(("classifier", est))
    return Pipeline(steps)


RISK_CANDIDATES = {   # name -> (factory, needs explicit sample weights for class balance)
    "Logistic regression": (lambda: _pipe(LogisticRegression(max_iter=2000, class_weight="balanced", C=0.5), True), False),
    "Random forest": (lambda: _pipe(RandomForestClassifier(n_estimators=300, min_samples_leaf=2,
                                                           class_weight="balanced_subsample", random_state=42, n_jobs=-1)), False),
    "Extra trees": (lambda: _pipe(ExtraTreesClassifier(n_estimators=300, min_samples_leaf=2,
                                                       class_weight="balanced", random_state=42, n_jobs=-1)), False),
    "Gradient boosting": (lambda: _pipe(GradientBoostingClassifier(n_estimators=150, max_depth=3, random_state=42)), True),
    "Hist gradient boosting": (lambda: _pipe(HistGradientBoostingClassifier(max_depth=4, learning_rate=0.05, max_iter=200,
                                                                            class_weight="balanced", random_state=42)), False),
}


def fit_risk(name, X, y):
    factory, needs_weights = RISK_CANDIDATES[name]
    model = factory()
    if needs_weights:
        model.fit(X, y, classifier__sample_weight=compute_sample_weight("balanced", y))
    else:
        model.fit(X, y)
    return model


def _high_scores(y_true, y_pred, hi):
    p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, labels=[hi], zero_division=0)
    return float(p[0]), float(r[0]), float(f[0])


def _cv_predictions(df, name, features):
    """Out-of-fold probabilities (expanding window over CV_VALIDATION_YEARS)."""
    P, Y, folds = [], [], []
    for vy in CV_VALIDATION_YEARS:
        tr = df[df["year"] < vy].dropna(subset=["tourist_arrivals_lag_12"])
        va = df[df["year"] == vy]
        m = fit_risk(name, tr[features], tr["overcrowding_encoded"])
        p = m.predict_proba(va[features])
        P.append(p)
        Y.append(va["overcrowding_encoded"].values)
        folds.append(f1_score(va["overcrowding_encoded"].values, p.argmax(1), average="macro"))
    return np.vstack(P), np.concatenate(Y), float(np.mean(folds))


def fit_temperature(P, y):
    grid = np.linspace(0.4, 3.0, 66)
    losses = [log_loss(y, mlutil.calibrate(P, t), labels=[0, 1, 2]) for t in grid]
    return float(grid[int(np.argmin(losses))])


def tune_high_threshold(P_cal, y, classes, beta=1.5):
    """Probability at which 'High' is announced, chosen on out-of-fold validation data only.
    Uses F-beta with beta 1.5 (recall counts a bit more than precision: missing a crowded month
    is worse than a false alarm). Among thresholds within 2% of the best score, the HIGHEST is
    taken, so the rule is no more trigger-happy than necessary."""
    hi = list(classes).index("High")
    grid = np.arange(0.10, 0.61, 0.01)
    scores = []
    for t in grid:
        p, r, _ = _high_scores(y, mlutil.decide(P_cal, classes, t), hi)
        b2 = beta ** 2
        scores.append((1 + b2) * p * r / (b2 * p + r) if (b2 * p + r) > 0 else 0.0)
    best = max(scores)
    ok = [t for t, sc in zip(grid, scores) if sc >= 0.98 * best]
    return float(round(max(ok), 2))


def _ece(P, y, bins=10):
    conf, pred = P.max(1), P.argmax(1)
    edges, total = np.linspace(0, 1, bins + 1), 0.0
    for lo, hi_ in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi_)
        if m.any():
            total += m.mean() * abs((pred[m] == y[m]).mean() - conf[m].mean())
    return float(total)


def _brier(P, y):
    onehot = np.eye(P.shape[1])[y]
    return float(((P - onehot) ** 2).sum(1).mean())


def _report(y, pred, classes):
    p, r, f, sup = precision_recall_fscore_support(y, pred, labels=list(range(len(classes))), zero_division=0)
    return {"accuracy": round(float(accuracy_score(y, pred)), 4),
            "macro_f1": round(float(f1_score(y, pred, average="macro")), 4),
            "per_class": {c: {"precision": round(float(p[i]), 3), "recall": round(float(r[i]), 3),
                              "f1": round(float(f[i]), 3), "support": int(sup[i])} for i, c in enumerate(classes)},
            "confusion_matrix": confusion_matrix(y, pred, labels=list(range(len(classes)))).tolist(),
            "labels": list(classes)}


def train_risk_model(df, train, test, risk_le):
    classes = list(risk_le.classes_)
    hi = classes.index("High")
    F = FEATURES["risk"]
    print("\n[Model 3] Overcrowding risk: comparing algorithms (validation years "
          f"{CV_VALIDATION_YEARS[0]}-{CV_VALIDATION_YEARS[-1]}, expanding window)")
    table, oof = [], {}
    for name in RISK_CANDIDATES:
        P, Y, macro = _cv_predictions(df, name, F)
        oof[name] = (P, Y)
        pred = P.argmax(1)
        hp, hr, hf = _high_scores(Y, pred, hi)
        table.append({"model": name, "macro_f1": round(macro, 3), "high_precision": round(hp, 3), "high_recall": round(hr, 3),
                      "high_f1": round(hf, 3), "accuracy": round(float(accuracy_score(Y, pred)), 3),
                      "log_loss": round(float(log_loss(Y, np.clip(P, 1e-9, 1), labels=[0, 1, 2])), 3)})
    comp = pd.DataFrame(table).sort_values(["macro_f1", "high_f1"], ascending=False).reset_index(drop=True)
    best = comp.loc[0, "model"]
    comp.to_csv(OUTPUTS_DIR / "risk_model_comparison.csv", index=False)
    print(comp.to_string(index=False))
    print(f"  > Selected: {best} (highest mean macro-F1 across validation years)")

    P, Y = oof[best]
    temperature = fit_temperature(P, Y)
    threshold = tune_high_threshold(mlutil.calibrate(P, temperature), Y, classes)
    print(f"  > Calibration temperature: {temperature:.2f} | High-risk threshold: P(High) >= {threshold:.2f}")
    RISK_CONFIG.update({"name": best, "temperature": temperature, "high_threshold": threshold, "classes": classes})

    # Do typical-weather inputs help? (tested, reported, not used unless they clearly help)
    weather_cols = ["avg_temperature_c", "rainfall_mm", "humidity_percent", "air_quality_index", "extreme_weather_days"]
    gains = []
    for vy in CV_VALIDATION_YEARS:
        trm = df["year"] < vy
        clim = df[trm].groupby(["destination_id", "month"])[weather_cols].mean().add_prefix("clim_").reset_index()
        d2 = df.merge(clim, on=["destination_id", "month"], how="left").sort_values(["destination_id", "year", "month"]).reset_index(drop=True)
        F2 = F + ["clim_" + c for c in weather_cols]
        tr = d2[d2["year"] < vy].dropna(subset=["tourist_arrivals_lag_12"])
        va = d2[d2["year"] == vy]
        m = fit_risk(best, tr[F2], tr["overcrowding_encoded"])
        gains.append(f1_score(va["overcrowding_encoded"], m.predict(va[F2]), average="macro"))
    base_macro = float(comp.loc[0, "macro_f1"])
    weather_macro = float(np.mean(gains))
    print(f"  > Typical-weather inputs: macro-F1 {weather_macro:.3f} vs {base_macro:.3f} without -> "
          f"{'not used (no clear gain)' if weather_macro - base_macro < 0.02 else 'would help'}")

    # Final evaluation on unseen years
    tr_final = df[train].dropna(subset=["tourist_arrivals_lag_12"])
    model = fit_risk(best, tr_final[F], tr_final["overcrowding_encoded"])
    yt = df.loc[test, "overcrowding_encoded"].values
    P_raw = model.predict_proba(df.loc[test, F])
    P_cal = mlutil.calibrate(P_raw, temperature)
    pred_arg = P_raw.argmax(1)
    pred_thr = mlutil.decide(P_cal, classes, threshold)
    rep_arg, rep_thr = _report(yt, pred_arg, classes), _report(yt, pred_thr, classes)
    calib = {"log_loss_raw": round(float(log_loss(yt, np.clip(P_raw, 1e-9, 1), labels=[0, 1, 2])), 3),
             "log_loss_calibrated": round(float(log_loss(yt, P_cal, labels=[0, 1, 2])), 3),
             "brier_raw": round(_brier(P_raw, yt), 3), "brier_calibrated": round(_brier(P_cal, yt), 3),
             "ece_raw": round(_ece(P_raw, yt), 3), "ece_calibrated": round(_ece(P_cal, yt), 3)}
    majority = float(pd.Series(yt).value_counts(normalize=True).max())
    for title, r in (("Plain most-likely class", rep_arg), ("With High-risk threshold (used by the website)", rep_thr)):
        h = r["per_class"]["High"]
        print(f"  > {title}: accuracy {r['accuracy']:.3f} | macro-F1 {r['macro_f1']:.3f} | "
              f"High precision {h['precision']:.2f} recall {h['recall']:.2f} F1 {h['f1']:.2f}")
    print(f"  > Calibration on unseen years: log-loss {calib['log_loss_raw']} -> {calib['log_loss_calibrated']}, "
          f"ECE {calib['ece_raw']} -> {calib['ece_calibrated']} | majority-class accuracy {majority:.3f}")
    print(classification_report(yt, pred_thr, target_names=classes))

    metrics = {"selected_model": best, "validation_years": list(CV_VALIDATION_YEARS), "comparison": table,
               "temperature": temperature, "high_threshold": threshold,
               "typical_weather_inputs": {"macro_f1_with": round(weather_macro, 3), "macro_f1_without": round(base_macro, 3),
                                          "used": bool(weather_macro - base_macro >= 0.02)},
               "test_years": f"{SPLIT_YEAR + 1}-{int(df['year'].max())}", "n_test": int(len(yt)),
               "majority_class_accuracy": round(majority, 3), "plain_argmax": rep_arg, "with_threshold": rep_thr,
               "calibration": calib,
               "note": "Probabilities are temperature-scaled on out-of-fold validation data. The High threshold trades some "
                       "precision for recall. Confidence values are only as good as the ECE above shows."}
    with open(MODELS_DIR / "risk_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)
    with open(MODELS_DIR / "risk_calibration.json", "w") as f:
        json.dump({"model": best, "temperature": temperature, "high_threshold": threshold, "classes": classes}, f, indent=2)
    return model, yt, pred_thr


def train_and_evaluate_models(df, risk_le):
    train = df["year"] <= SPLIT_YEAR
    test = ~train
    print(f"\n[INFO] Time split -> train years <= {SPLIT_YEAR}: {train.sum()} rows | "
          f"test years > {SPLIT_YEAR}: {test.sum()} rows")

    # --- Model 1: Demand ---
    print("\n[Model 1] Tourism demand (RandomForestRegressor)")
    demand_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("regressor", RandomForestRegressor(n_estimators=150, max_depth=12,
                                            random_state=42, n_jobs=-1)),
    ])
    demand_pipeline.fit(df.loc[train, FEATURES["demand"]], df.loc[train, "tourist_arrivals"])
    yd_test = df.loc[test, "tourist_arrivals"]
    yd_pred = demand_pipeline.predict(df.loc[test, FEATURES["demand"]])
    d_r2 = r2_score(yd_test, yd_pred)
    d_mae = mean_absolute_error(yd_test, yd_pred)
    d_rmse = np.sqrt(mean_squared_error(yd_test, yd_pred))
    base_r2 = r2_score(yd_test, df.loc[test, "tourist_arrivals_lag_12"])
    print(f"  > R2: {d_r2:.3f} | MAE: {d_mae:,.0f} | RMSE: {d_rmse:,.0f}")
    print(f"  > Baseline 'same month last year' R2: {base_r2:.3f}")

    # --- Model 2: Infrastructure readiness ---
    print("\n[Model 2] Infrastructure readiness (LinearRegression on its 6 indicators)")
    infra_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("regressor", LinearRegression()),
    ])
    infra_pipeline.fit(df.loc[train, FEATURES["infra"]], df.loc[train, "infrastructure_readiness_score"])
    yi_test = df.loc[test, "infrastructure_readiness_score"]
    yi_pred = infra_pipeline.predict(df.loc[test, FEATURES["infra"]])
    i_r2 = r2_score(yi_test, yi_pred)
    i_mae = mean_absolute_error(yi_test, yi_pred)
    print(f"  > R2: {i_r2:.4f} | MAE: {i_mae:.3f}")
    print("  > Learned weights of the readiness index:")
    for name, w in zip(FEATURES["infra"], infra_pipeline.named_steps["regressor"].coef_):
        print(f"      {name:30s} {w:+.3f}")

    # --- Model 3: Overcrowding risk (compare, calibrate, tune) ---
    risk_pipeline, yr_test, yr_pred = train_risk_model(df, train, test, risk_le)

    joblib.dump(demand_pipeline, MODELS_DIR / "demand_model.pkl")
    joblib.dump(infra_pipeline, MODELS_DIR / "infra_model.pkl")
    joblib.dump(risk_pipeline, MODELS_DIR / "risk_model.pkl")
    print(f"[SUCCESS] Models saved to '{MODELS_DIR}'")

    save_explainability(df, train, test, demand_pipeline, infra_pipeline, risk_pipeline)
    generate_evaluation_reports(yd_test, yd_pred, yr_test, yr_pred,
                                demand_pipeline, FEATURES["demand"], risk_le.classes_)



# ==========================================
# 3b. EXPLAINABILITY
# ==========================================
# Inputs are explained in groups (several columns carry the same kind of
# information, e.g. the lag columns), which is easier to read and more honest
# than splitting importance between near-identical columns.
EXPLAIN_GROUPS = {
    "Destination & capacity": ["destination_encoded", "type_encoded"] + CAPACITY,
    "Same month last year": ["tourist_arrivals_lag_12"],
    "Recent months": ["tourist_arrivals_lag_1", "tourist_arrivals_lag_2",
                      "tourist_arrivals_lag_3", "tourist_arrivals_rolling_mean_3"],
    "Month & season": ["month", "season_encoded", "is_holiday_month"],
    "Events & festivals": ["major_event_count", "major_festival_flag", "event_impact_score"],
    "Long-term trend (year)": ["year"],
}
INDICATOR_NAMES = {
    "emergency_service_score": "Emergency services",
    "cleanliness_score": "Cleanliness",
    "sustainability_score": "Sustainability",
    "transport_reliability_score": "Transport reliability",
    "road_accessibility_score": "Road access",
    "water_availability_index": "Water availability",
}
assert set(sum(EXPLAIN_GROUPS.values(), [])) == set(FEATURES["demand"]) == set(FEATURES["risk"]), \
    "EXPLAIN_GROUPS must cover exactly the demand/risk features"


def group_permutation_importance(model, X, y, score_fn, n_repeats=20, seed=42, predict=None):
    """Drop in score when one group of inputs is shuffled across rows (unseen data)."""
    rng = np.random.RandomState(seed)
    predict = predict or model.predict
    base = score_fn(y, predict(X))
    out = {}
    for name, cols in EXPLAIN_GROUPS.items():
        drops = []
        for _ in range(n_repeats):
            Xp = X.copy()
            Xp[cols] = Xp[cols].values[rng.permutation(len(Xp))]
            drops.append(base - score_fn(y, predict(Xp)))
        out[name] = (float(np.mean(drops)), float(np.std(drops)))
    return base, out


def _shares(values):
    pos = {k: max(v, 0.0) for k, v in values.items()}
    total = sum(pos.values()) or 1.0
    return {k: v / total for k, v in pos.items()}


def save_explainability(df, train, test, demand_pipe, infra_pipe, risk_pipe):
    print("\n[INFO] Computing feature importance on unseen years...")
    Xd, yd = df.loc[test, FEATURES["demand"]], df.loc[test, "tourist_arrivals"]
    Xr, yr = df.loc[test, FEATURES["risk"]], df.loc[test, "overcrowding_encoded"]
    d_base, d_perm = group_permutation_importance(demand_pipe, Xd, yd, r2_score)
    cfg = RISK_CONFIG
    r_base, r_perm = group_permutation_importance(
        risk_pipe, Xr, yr, lambda a, b: f1_score(a, b, average="macro"),
        predict=lambda X: mlutil.decide(mlutil.calibrate(risk_pipe.predict_proba(X), cfg["temperature"]),
                                        cfg["classes"], cfg["high_threshold"]))

    def builtin(pipe, step, cols):
        fi = getattr(pipe.named_steps[step], "feature_importances_", None)
        if fi is None:                      # e.g. logistic regression has no built-in importance
            return {g: None for g in EXPLAIN_GROUPS}
        imp = dict(zip(cols, fi))
        return _shares({g: sum(imp[c] for c in cs) for g, cs in EXPLAIN_GROUPS.items()})

    def block(score_name, base, perm, built):
        sh = _shares({k: v[0] for k, v in perm.items()})
        return {"score_name": score_name, "baseline_score": round(base, 4),
                "permutation": {k: {"drop": round(v[0], 4), "std": round(v[1], 4),
                                    "share": round(sh[k], 4)} for k, v in perm.items()},
                "builtin_share": {k: (None if v is None else round(v, 4)) for k, v in built.items()}}

    coefs = infra_pipe.named_steps["regressor"].coef_
    result = {
        "test_years": f"{SPLIT_YEAR + 1}-{int(df['year'].max())}",
        "groups": EXPLAIN_GROUPS,
        "demand": block("R2", d_base, d_perm, builtin(demand_pipe, "regressor", FEATURES["demand"])),
        "risk": block("macro-F1", r_base, r_perm, builtin(risk_pipe, "classifier", FEATURES["risk"])),
        "readiness": {"intercept": round(float(infra_pipe.named_steps["regressor"].intercept_), 4),
                      "indicators": [{"feature": f, "name": INDICATOR_NAMES[f], "weight": round(float(w), 4)}
                                     for f, w in zip(FEATURES["infra"], coefs)]},
    }
    with open(MODELS_DIR / "explainability.json", "w") as f:
        json.dump(result, f, indent=2)
    for title, key in (("Demand (R2 lost when shuffled)", "demand"), ("Risk (macro-F1 lost when shuffled)", "risk")):
        print(f"  {title}")
        for g, v in sorted(result[key]["permutation"].items(), key=lambda kv: -kv[1]["share"]):
            print(f"    {g:26s} share {v['share']*100:5.1f}%   drop {v['drop']:+.3f} (+-{v['std']:.3f})")
    print("[SUCCESS] Explainability saved -> models/explainability.json")


# ==========================================
# 4. GRAPHS
# ==========================================
def generate_evaluation_reports(yd_test, yd_pred, yr_test, yr_pred, demand_pipeline,
                                feature_names, risk_classes):
    print("\n[INFO] Generating evaluation graphs...")

    plt.figure(figsize=(6, 5))
    sns.scatterplot(x=yd_test, y=yd_pred, alpha=0.7, color="teal")
    plt.plot([yd_test.min(), yd_test.max()], [yd_test.min(), yd_test.max()], "r--", lw=2)
    plt.xlabel("Actual Tourist Arrivals")
    plt.ylabel("Predicted Tourist Arrivals")
    plt.title("Demand: Actual vs Predicted (unseen years)")
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "demand_actual_vs_predicted.png")
    plt.close()

    plt.figure(figsize=(10, 6))
    importances = demand_pipeline.named_steps["regressor"].feature_importances_
    idx = np.argsort(importances)[::-1][:15]
    plt.bar(range(len(idx)), importances[idx], color="cornflowerblue")
    plt.xticks(range(len(idx)), [feature_names[i] for i in idx], rotation=45, ha="right")
    plt.title("Top Feature Importances (Demand Model)")
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "feature_importance.png")
    plt.close()

    plt.figure(figsize=(6, 5))
    cm = confusion_matrix(yr_test, yr_pred)
    sns.heatmap(cm, annot=True, fmt="d", cmap="Blues", cbar=False,
                xticklabels=risk_classes, yticklabels=risk_classes)
    plt.xlabel("Predicted Risk")
    plt.ylabel("Actual Risk")
    plt.title("Overcrowding Risk - Confusion Matrix (unseen years)")
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "overcrowding_confusion_matrix.png")
    plt.close()
    print(f"[SUCCESS] Graphs saved to '{OUTPUTS_DIR}'")


# ==========================================
# 5. INFERENCE (used by the test below)
# ==========================================
def predict_tourism_city(row: dict):
    """Predict from ONE dataset row (needs destination_id, destination_type, season
    plus the feature columns). Returns a dict with the three predictions."""
    try:
        feats = joblib.load(MODELS_DIR / "feature_columns.pkl")
        r = dict(row)
        for enc_name, col in [("season", "season"), ("destination", "destination_id"),
                              ("type", "destination_type")]:
            le = joblib.load(MODELS_DIR / f"{enc_name}_encoder.pkl")
            r[f"{enc_name}_encoded"] = le.transform([str(r[col])])[0]

        def frame(cols):
            return pd.DataFrame([r]).reindex(columns=cols).astype(float)

        demand = joblib.load(MODELS_DIR / "demand_model.pkl").predict(frame(feats["demand"]))[0]
        ready = joblib.load(MODELS_DIR / "infra_model.pkl").predict(frame(feats["infra"]))[0]
        cal = json.loads((MODELS_DIR / "risk_calibration.json").read_text())
        probs = mlutil.calibrate(joblib.load(MODELS_DIR / "risk_model.pkl").predict_proba(frame(feats["risk"])), cal["temperature"])
        label = cal["classes"][int(mlutil.decide(probs, cal["classes"], cal["high_threshold"])[0])]
        return {"predicted_tourist_arrivals": round(float(demand), 2),
                "infrastructure_readiness_score": round(float(ready), 2),
                "overcrowding_risk_level": label, "status": "SUCCESS"}
    except Exception as e:
        return {"status": "ERROR", "message": str(e)}



# ==========================================
# 5b. FORECASTING THE FUTURE
# ==========================================
def typical_calendar(train):
    """Typical calendar/event values per destination and month (future events are unknown)."""
    g = train.groupby(["destination_id", "month"])
    return g.agg(
        is_holiday_month=("is_holiday_month", "first"),
        season_encoded=("season_encoded", "first"),
        major_event_count=("major_event_count", lambda x: x.mode().iloc[0]),
        major_festival_flag=("major_festival_flag", lambda x: x.mode().iloc[0]),
        event_impact_score=("event_impact_score", "median"),
    )


def fit_forecast_models(train):
    """Demand + risk models for forecasting (rows need a full year of history)."""
    tr = train.dropna(subset=["tourist_arrivals_lag_12"])
    demand = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("regressor", RandomForestRegressor(n_estimators=150, max_depth=12,
                                            random_state=42, n_jobs=-1)),
    ]).fit(tr[FEATURES["demand"]], tr["tourist_arrivals"])
    risk = fit_risk(RISK_CONFIG["name"], tr[FEATURES["risk"]], tr["overcrowding_encoded"])
    return demand, risk


def recursive_forecast(train, steps, demand_model, risk_model, risk_classes):
    """Forecast `steps` months after the last month in `train`. Every forecast
    month becomes the 'past' for the next one (lags are built from forecasts)."""
    typ = typical_calendar(train)
    dests = sorted(train["destination_id"].unique())
    last = train["t"].max()
    enc = train.groupby("destination_id")["destination_encoded"].first().to_dict()
    tenc = train.groupby("destination_id")["type_encoded"].first().to_dict()
    cap = {d: train[train["destination_id"] == d].iloc[-1][CAPACITY].to_dict() for d in dests}
    hist = {d: dict(zip(g["t"], g["tourist_arrivals"])) for d, g in train.groupby("destination_id")}
    out = []
    for step in range(1, steps + 1):
        p = last + step
        rows = []
        for d in dests:
            r = {"year": p.year, "month": p.month,
                 "destination_encoded": enc[d], "type_encoded": tenc[d]}
            r.update(typ.loc[(d, p.month)].to_dict())
            r.update(cap[d])
            for k in (1, 2, 3, 12):
                r[f"tourist_arrivals_lag_{k}"] = hist[d][p - k]
            r["tourist_arrivals_rolling_mean_3"] = np.mean([hist[d][p - k] for k in (1, 2, 3)])
            rows.append(r)
        X = pd.DataFrame(rows)
        pred = demand_model.predict(X[FEATURES["demand"]])
        proba = mlutil.calibrate(risk_model.predict_proba(X[FEATURES["risk"]]), RISK_CONFIG["temperature"])
        for i, d in enumerate(dests):
            hist[d][p] = float(pred[i])
            row = {"destination_id": d, "year": p.year, "month": p.month, "step": step,
                   "year_ahead": (step - 1) // 12 + 1, "predicted_arrivals": float(pred[i])}
            for j, c in enumerate(risk_classes):
                row[f"p_{str(c).lower()}"] = float(proba[i][j])
            out.append(row)
    return pd.DataFrame(out)


def backtest_forecast(df, risk_le, origins=(2022, 2023, 2024)):
    """Pretend it is Dec of each origin year, forecast forward, compare with what really happened."""
    print("\n[INFO] Backtesting the forecast on past years...")
    key = ["destination_id", "year", "month"]
    actual = df[key + ["tourist_arrivals", "overcrowding_risk_level"]]
    last_year_same_month = df.set_index(key)["tourist_arrivals"]
    frames = []
    for o in origins:
        train = df[df["year"] <= o]
        steps = min(FORECAST_STEPS, int((df["t"].max() - train["t"].max()).n))
        dm, rm = fit_forecast_models(train)
        fc = recursive_forecast(train, steps, dm, rm, risk_le.classes_)
        fc["origin"] = o
        fc["baseline"] = [last_year_same_month[(d, o, m)] for d, m in zip(fc["destination_id"], fc["month"])]
        frames.append(fc)
    bt = pd.concat(frames).merge(actual, on=key)
    bt["ape"] = (bt["predicted_arrivals"] - bt["tourist_arrivals"]).abs() / bt["tourist_arrivals"]
    bt["ape_base"] = (bt["baseline"] - bt["tourist_arrivals"]).abs() / bt["tourist_arrivals"]
    bt["bias"] = (bt["predicted_arrivals"] - bt["tourist_arrivals"]) / bt["tourist_arrivals"]
    prob_cols = [f"p_{str(c).lower()}" for c in risk_le.classes_]
    bt["risk_pred"] = [risk_le.classes_[i] for i in mlutil.decide(bt[prob_cols].values, risk_le.classes_, RISK_CONFIG["high_threshold"])]
    tot = bt.groupby(["origin", "year", "month", "year_ahead"]).agg(
        p=("predicted_arrivals", "sum"), a=("tourist_arrivals", "sum")).reset_index()
    tot["ape"] = (tot["p"] - tot["a"]).abs() / tot["a"]

    summary = {}
    print(f"  {'year ahead':>10} | {'model error':>11} | {'same-as-last-year':>17} | {'80% within':>10} | "
          f"{'risk acc.':>9} | {'High recall':>11}")
    for ya, g in bt.groupby("year_ahead"):
        hi = g[g["overcrowding_risk_level"] == "High"]
        t = tot[tot["year_ahead"] == ya]
        summary[str(int(ya))] = {
            "mape": round(float(g["ape"].mean()), 4),
            "mape_baseline": round(float(g["ape_base"].mean()), 4),
            "bias": round(float(g["bias"].mean()), 4),
            "q80": round(float(g["ape"].quantile(0.8)), 4),
            "q80_total": round(float(t["ape"].quantile(0.8)), 4),
            "mape_total": round(float(t["ape"].mean()), 4),
            "risk_accuracy": round(float((g["risk_pred"] == g["overcrowding_risk_level"]).mean()), 4),
            "high_recall": round(float((hi["risk_pred"] == "High").mean()), 4) if len(hi) else None,
            "n": int(len(g)),
        }
        m = summary[str(int(ya))]
        print(f"  {int(ya):>10} | {m['mape']*100:>10.1f}% | {m['mape_baseline']*100:>16.1f}% | "
              f"+-{m['q80']*100:>7.1f}% | {m['risk_accuracy']*100:>8.0f}% | "
              f"{(m['high_recall'] or 0)*100:>10.0f}%")
    return summary


def run_forecasting(df, risk_le):
    summary = backtest_forecast(df, risk_le)
    print(f"\n[INFO] Training on ALL data ({df['year'].min()}-{df['year'].max()}) and forecasting "
          f"{FORECAST_STEPS} months ahead...")
    dm, rm = fit_forecast_models(df)
    fc = recursive_forecast(df, FORECAST_STEPS, dm, rm, risk_le.classes_)
    names = df.groupby("destination_id")["destination_name"].first()
    fc.insert(1, "destination_name", fc["destination_id"].map(names))
    prob_cols = [f"p_{str(c).lower()}" for c in risk_le.classes_]
    fc["risk_level"] = [risk_le.classes_[i] for i in mlutil.decide(fc[prob_cols].values, risk_le.classes_, RISK_CONFIG["high_threshold"])]
    band = fc["year_ahead"].map(lambda y: summary[str(min(int(y), max(int(k) for k in summary)))]["q80"])
    fc["low"] = (fc["predicted_arrivals"] * (1 - band)).round().astype(int)
    fc["high"] = (fc["predicted_arrivals"] * (1 + band)).round().astype(int)
    fc["predicted_arrivals"] = fc["predicted_arrivals"].round().astype(int)
    fc = fc.round({c: 3 for c in prob_cols})
    fc.to_csv(MODELS_DIR / "forecast.csv", index=False)
    with open(MODELS_DIR / "forecast_backtest.json", "w") as f:
        json.dump({"data_ends": str(df["t"].max()), "steps": FORECAST_STEPS, "by_year_ahead": summary}, f, indent=2)
    print(f"[SUCCESS] Forecast saved ({len(fc)} rows) -> {MODELS_DIR / 'forecast.csv'}")

    # graph: total arrivals, history + forecast + range
    hist = df.groupby("t")["tourist_arrivals"].sum().iloc[-36:]
    tot = fc.groupby(["year", "month"]).agg(v=("predicted_arrivals", "sum")).reset_index()
    tot["t"] = pd.to_datetime(dict(year=tot["year"], month=tot["month"], day=1))
    q = tot["year"].map(lambda y: summary[str(min(y - int(df["year"].max()), max(int(k) for k in summary)))]["q80_total"])
    plt.figure(figsize=(10, 4.5))
    plt.plot(hist.index.to_timestamp(), hist.values, color="navy", label="Actual (all destinations)")
    plt.plot(tot["t"], tot["v"], color="teal", linestyle="--", label="Forecast")
    plt.fill_between(tot["t"], tot["v"] * (1 - q), tot["v"] * (1 + q), color="teal", alpha=0.15, label="Likely range (80%)")
    plt.title("Total tourist arrivals: history and forecast")
    plt.legend()
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "forecast_total.png")
    plt.close()
    return fc


# ==========================================
# 6. MAIN
# ==========================================
if __name__ == "__main__":
    df_master = load_actual_datasets()
    df, risk_le = preprocess_data(df_master)
    train_and_evaluate_models(df, risk_le)
    run_forecasting(df, risk_le)

    print("\n" + "=" * 40)
    print("RELOAD TEST ON A HELD-OUT (2025) ROW")
    print("=" * 40)
    sample = df[df["year"] == df["year"].max()].iloc[0]
    result = predict_tourism_city(sample.to_dict())
    for k, v in result.items():
        print(f"  - {k}: {v}")
    print(f"  (actual arrivals: {sample['tourist_arrivals']:,.0f} | actual readiness: "
          f"{sample['infrastructure_readiness_score']} | actual risk: {sample['overcrowding_risk_level']})")
    import sklearn
    with open(MODELS_DIR / "model_meta.json", "w") as f:
        json.dump({"sklearn": sklearn.__version__, "numpy": np.__version__, "pandas": pd.__version__,
                   "joblib": joblib.__version__, "python": platform.python_version(),
                   "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "risk_model": RISK_CONFIG.get("name")}, f, indent=2)
    print("\n[SUCCESS] Pipeline finished." if result["status"] == "SUCCESS"
          else f"\n[FAILURE] {result.get('message')}")
