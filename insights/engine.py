"""Machine-learning engine for the pharmacy.

Two models are trained from the exported CSV files:

1. Demand forecast  - predicts daily revenue and units sold for the next 30 days.
2. Stockout risk    - predicts, for every product currently in stock, the probability
                      that it runs out within the next 14 days (+ a reorder suggestion).

Everything is computed with pandas / scikit-learn and written to one JSON file
(`results.json`) that the web pages read, so the website never trains on a request.
"""
from __future__ import annotations

import collections
import hashlib
import itertools
import json
import re
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from django.conf import settings
from sklearn.cluster import DBSCAN, KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import GradientBoostingRegressor, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import silhouette_score, average_precision_score, f1_score, precision_recall_curve, precision_score, recall_score, roc_auc_score

DATA_DIR = Path(settings.PHARMA_DATA_DIR)
ART_DIR = Path(getattr(settings, "ML_ARTIFACT_DIR", Path(settings.BASE_DIR) / "insights" / "artifacts"))
RESULTS = ART_DIR / "results.json"
SOURCE_FILES = ["FactSales.csv", "FactPurchases.csv", "FactMouv.csv", "DimProduct.csv", "DimSupplier.csv", "DocType.csv"]

HORIZON = 30            # forecast days
STOCK_HORIZON = 14      # stockout look-ahead (days)
HIGH_PROB = 0.35        # "High" tier; between the alert threshold and this value = "Medium"
SEED = 42
TARGETS = {"recall": 0.80, "f1": 0.75, "mae_gain": 15.0}   # SMART objectives of the project


# --------------------------------------------------------------------------- data
def fingerprint() -> str:
    """Changes whenever one of the CSV files changes -> triggers automatic retraining."""
    h = hashlib.sha1()
    for name in SOURCE_FILES:
        p = DATA_DIR / name
        if p.exists():
            st = p.stat()
            h.update(f"{name}:{st.st_size}:{st.st_mtime_ns}".encode())
    return h.hexdigest()[:16]


def data_available() -> bool:
    return all((DATA_DIR / n).exists() for n in SOURCE_FILES)


def _read(name: str) -> pd.DataFrame:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return pd.read_csv(DATA_DIR / name, dtype=str, encoding=enc, keep_default_na=False)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Cannot decode {name}")


def _num(s: pd.Series) -> pd.Series:
    """'12,270' (French decimal comma) -> 12.27"""
    return pd.to_numeric(s.str.replace(" ", "", regex=False).str.replace(",", ".", regex=False), errors="coerce").fillna(0.0)


def load() -> dict:
    sales = _read("FactSales.csv")
    sales["qty"] = _num(sales["Quantity"])
    sales["ht"] = _num(sales["TotalHT"])
    sales["date"] = pd.to_datetime(sales["DateKey"], format="%Y%m%d")
    mv = _read("FactMouv.csv")
    mv["bal"] = _num(mv["BalanceAfter"])
    mv["chg"] = _num(mv["QuantityChange"])
    mv["type"] = mv["MovementTypeKey"].astype(int)
    mv["mk"] = mv["MovementKey"].astype(int)
    mv["dt"] = pd.to_datetime(mv["MovementDateTime"])
    pur = _read("FactPurchases.csv")
    pur["date"] = pd.to_datetime(pur["DateKey"], format="%Y%m%d")
    pur["qty"] = _num(pur["Quantity"])
    pur["tht"] = _num(pur["TotalHT"])
    prod = _read("DimProduct.csv").set_index("ProductKey")["ProductName"].to_dict()
    sup_df = _read("DimSupplier.csv").set_index("SupplierKey")
    sup, sup_email = sup_df["SupplierName"].to_dict(), sup_df["Email"].to_dict()
    cust = _read("DimCustomer.csv").set_index("CustomerKey")
    return {"sales": sales, "mv": mv, "pur": pur, "prod": prod, "sup": sup, "sup_email": sup_email, "cust": cust}


def _f(x, nd=2):
    x = float(x)
    return None if (math.isnan(x) or math.isinf(x)) else round(x, nd)


# ------------------------------------------------------------------ demand forecast
def _daily_series(sales: pd.DataFrame) -> pd.DataFrame:
    s = sales[sales["date"] >= "2024-10-01"]            # 30 Sep 2024 is only the system start-up day
    d = s.groupby("date").agg(revenue=("ht", "sum"), units=("qty", "sum"))
    return d.reindex(pd.date_range(d.index.min(), d.index.max()), fill_value=0.0)


def _calendar(dates: pd.DatetimeIndex) -> pd.DataFrame:
    return pd.DataFrame({"wd": dates.weekday, "dom": dates.day, "eom": (dates.days_in_month - dates.day <= 2).astype(int),
                         "som": (dates.day <= 3).astype(int)}, index=dates)


def _origin_stats(y: np.ndarray, wd: np.ndarray, o: int) -> tuple:
    """Everything the model may know at origin day `o` (inclusive)."""
    hist = y[: o + 1]
    opn = hist > 0
    last28 = y[max(0, o - 27): o + 1]
    last7 = y[max(0, o - 6): o + 1]
    lvl28 = last28[last28 > 0].mean() if (last28 > 0).any() else (hist[opn].mean() if opn.any() else 0.0)
    lvl7 = last7[last7 > 0].mean() if (last7 > 0).any() else lvl28
    mean_open = hist[opn].mean() if opn.any() else 0.0
    wdf, p_open = np.ones(7), np.zeros(7)
    for k in range(7):
        m = wd[: o + 1] == k
        if m.any():
            p_open[k] = (hist[m] > 0).mean()
            if (hist[m] > 0).any() and mean_open > 0:
                wdf[k] = hist[m][hist[m] > 0].mean() / mean_open
    return lvl28, lvl7, wdf, p_open, hist.mean()


def _rows(y, cal, origins, t_max):
    X, T, meta = [], [], []
    wd, dom, eom, som = cal["wd"].values, cal["dom"].values, cal["eom"].values, cal["som"].values
    for o in origins:
        lvl28, lvl7, wdf, p_open, _ = _origin_stats(y, wd, o)
        if lvl28 <= 0:
            continue
        for h in range(1, HORIZON + 1):
            t = o + h
            if t > t_max:
                break
            if y[t] <= 0:           # the model learns the size of an open day, opening probability is separate
                continue
            X.append([h, wd[t], dom[t], eom[t], som[t], lvl7 / lvl28, wdf[wd[t]], p_open[wd[t]]])
            T.append(y[t] / lvl28)
            meta.append((o, t))
    return np.array(X, float), np.array(T, float), meta


def _fit_gbm(X, T):
    m = GradientBoostingRegressor(loss="absolute_error", n_estimators=120, max_depth=2, learning_rate=0.05,
                                  subsample=0.8, min_samples_leaf=8, random_state=SEED)
    return m.fit(X, T)


def _predict_window(model_name, model, y, cal, o, n_days):
    """Expected revenue for days o+1..o+n_days using only information up to day o."""
    wd = cal["wd"].values
    lvl28, lvl7, wdf, p_open, hist_mean = _origin_stats(y, wd, o)
    out = []
    for h in range(1, n_days + 1):
        t = o + h
        w = int(cal["wd"].values[t])
        if model_name == "Historical average":
            out.append(hist_mean)
        elif model_name == "Weekday average":
            out.append(p_open[w] * wdf[w] * (y[: o + 1][y[: o + 1] > 0].mean()))
        elif model_name == "Recent level × weekday":
            out.append(p_open[w] * wdf[w] * lvl28)
        elif model_name == "Blend (weekday + recent)":
            long_run = y[: o + 1][y[: o + 1] > 0].mean()
            out.append(p_open[w] * wdf[w] * 0.5 * (long_run + lvl28))
        else:
            ratio = model.predict(np.array([[h, w, cal["dom"].values[t], cal["eom"].values[t], cal["som"].values[t],
                                             lvl7 / lvl28, wdf[w], p_open[w]]]))[0]
            out.append(p_open[w] * ratio * lvl28)
    return np.array(out)


MODELS = ["Historical average", "Weekday average", "Recent level × weekday", "Blend (weekday + recent)", "Gradient boosting"]


def forecast_one(series: pd.Series, future_dates: pd.DatetimeIndex) -> dict:
    y_raw = series.values.astype(float)
    open_vals = y_raw[y_raw > 0]
    cap = float(5 * np.median(open_vals)) if len(open_vals) else 0.0
    y = np.minimum(y_raw, cap) if cap else y_raw      # one-off bulk days (> 5x a normal day) are capped for training only
    n = len(y)
    all_dates = series.index.append(future_dates)
    cal = _calendar(all_dates)
    # --- rolling-origin evaluation: 3 folds x 30 days -------------------------------------
    fold_origins = [n - 1 - HORIZON * k for k in (3, 2, 1)]
    scores = {m: [] for m in MODELS}
    kept = {m: [] for m in MODELS}                  # (actual, predicted) per fold, to build honest error ranges
    for o in fold_origins:
        X, T, _ = _rows(y, cal, range(27, o), t_max=o)           # training targets strictly before the test window
        gbm = _fit_gbm(X, T)
        actual = y_raw[o + 1: o + 1 + HORIZON]           # scored against the real, uncapped sales
        for m in MODELS:
            pred = _predict_window(m, gbm, y, cal, o, HORIZON)
            scores[m].append(np.abs(actual - pred).mean())
            kept[m].append((actual, pred))
    mae = {m: float(np.mean(v)) for m, v in scores.items()}
    best = min(MODELS[1:], key=lambda m: mae[m])
    base = mae["Historical average"]
    # --- final fit on all data and forecast ------------------------------------------------
    X, T, _ = _rows(y, cal, range(27, n - 1), t_max=n - 1)
    gbm = _fit_gbm(X, T)
    pred = _predict_window(best, gbm, y, cal, n - 1, HORIZON)
    # --- uncertainty: ratios actual/predicted of the winning model on unseen days --------------
    ratios = np.concatenate([a[p > 0] / p[p > 0] for a, p in kept[best]])
    q10, q90 = np.quantile(ratios, [0.10, 0.90]) if len(ratios) > 20 else (0.6, 1.4)
    fold_tot = np.array([a.sum() / p.sum() for a, p in kept[best] if p.sum() > 0])
    lo_r = float(min(fold_tot.min(), 1.0)) if len(fold_tot) else 0.7           # how far reality landed from the forecast
    hi_r = float(max(fold_tot.max(), 1.0)) if len(fold_tot) else 1.3           # in the past test windows
    tot_lo, tot_hi = pred.sum() * lo_r, pred.sum() * hi_r
    return {"pred": pred, "low": pred * min(q10, 1.0), "high": pred * max(q90, 1.0), "best": best, "cap": cap,
            "total_low": float(tot_lo), "total_high": float(tot_hi), "ratio_lo": lo_r, "ratio_hi": hi_r,
            "mae": {m: _f(v, 1) for m, v in mae.items()},
            "gain": _f((base - mae[best]) / base * 100, 1) if base else 0.0}


def forecast_block(data: dict) -> dict:
    daily = _daily_series(data["sales"])
    last = daily.index.max()
    future = pd.date_range(last + pd.Timedelta(days=1), periods=HORIZON)
    rev = forecast_one(daily["revenue"], future)
    units = forecast_one(daily["units"], future)
    hist60 = daily.tail(60)
    prev30 = float(daily["revenue"].tail(HORIZON).sum())
    next30 = float(rev["pred"].sum())
    wd_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    open_days = daily[daily["revenue"] > 0]
    prof = open_days.groupby(open_days.index.weekday)["revenue"].mean().reindex(range(7)).fillna(0)
    best_i = int(np.argmax(rev["pred"]))
    return {
        "last_date": str(last.date()),
        "history": {"dates": [str(d.date()) for d in hist60.index], "revenue": [_f(v, 0) for v in hist60["revenue"]],
                    "units": [_f(v, 0) for v in hist60["units"]]},
        "forecast": {"dates": [str(d.date()) for d in future], "revenue": [_f(v, 0) for v in rev["pred"]],
                     "low": [_f(v, 0) for v in rev["low"]], "high": [_f(v, 0) for v in rev["high"]],
                     "units": [_f(v, 0) for v in units["pred"]]},
        "summary": {"next30_revenue": _f(next30, 0), "prev30_revenue": _f(prev30, 0),
                    "change_pct": _f((next30 / prev30 - 1) * 100, 1) if prev30 else None,
                    "next30_units": _f(units["pred"].sum(), 0),
                    "next30_low": _f(rev["total_low"], 0), "next30_high": _f(rev["total_high"], 0), "outlier_cap": _f(rev["cap"], 0),
                    "ratio_lo": _f(rev["ratio_lo"], 2), "ratio_hi": _f(rev["ratio_hi"], 2),
                    "peak_day": str(future[best_i].date()), "peak_revenue": _f(rev["pred"][best_i], 0),
                    "avg_open_day": _f(open_days["revenue"].mean(), 0),
                    "typical30": _f(daily["revenue"].mean() * HORIZON, 0)},
        "weekday": {"labels": wd_names, "revenue": [_f(v, 0) for v in prof]},
        "metrics": {"revenue": {"best": rev["best"], "mae": rev["mae"], "gain_pct": rev["gain"]},
                    "units": {"best": units["best"], "mae": units["mae"], "gain_pct": units["gain"]},
                    "folds": 3, "train_days": int(len(daily))},
    }


# ---------------------------------------------------------------------- stockout risk
FEATURES = ["balance", "sold_7d", "sold_14d", "sold_30d", "sold_60d", "sale_lines_30d", "days_since_sale", "daily_demand",
            "cover_days", "demand_trend", "days_since_receipt", "receipts_60d", "neg_share_60d", "min_balance_30d"]
LABELS = {"balance": "Current stock", "sold_7d": "Units sold (7d)", "sold_14d": "Units sold (14d)", "sold_30d": "Units sold (30d)",
          "sold_60d": "Units sold (60d)", "sale_lines_30d": "Sales lines (30d)", "days_since_sale": "Days since last sale",
          "daily_demand": "Daily demand", "cover_days": "Days of cover", "demand_trend": "Demand trend",
          "days_since_receipt": "Days since last delivery", "receipts_60d": "Deliveries (60d)",
          "neg_share_60d": "Past shortage share", "min_balance_30d": "Lowest stock (30d)"}


class Panels:
    def __init__(self, data: dict):
        mv, sales = data["mv"].sort_values(["dt", "mk"]), data["sales"]
        self.keys = pd.Index(mv["ProductKey"].unique()).union(pd.Index(sales["ProductKey"].unique()))
        self.dates = pd.date_range(mv["dt"].min().normalize(), max(mv["dt"].max().normalize(), sales["date"].max()))
        P, D = len(self.keys), len(self.dates)
        self.P, self.D = P, D
        di = (mv["dt"].dt.normalize() - self.dates[0]).dt.days.values
        pi = self.keys.get_indexer(mv["ProductKey"])
        g = pd.DataFrame({"p": pi, "d": di, "bal": mv["bal"].values}).groupby(["p", "d"])["bal"].agg(["last", "min"])
        last_arr, min_arr = np.full((P, D), np.nan), np.full((P, D), np.nan)
        idx = g.index.to_frame().values
        last_arr[idx[:, 0], idx[:, 1]], min_arr[idx[:, 0], idx[:, 1]] = g["last"].values, g["min"].values
        self.B = pd.DataFrame(last_arr).ffill(axis=1).fillna(0.0).to_numpy()
        self.Bmin = np.where(np.isnan(min_arr), self.B, np.minimum(min_arr, self.B))
        S, L, R = np.zeros((P, D)), np.zeros((P, D)), np.zeros((P, D))
        sp = self.keys.get_indexer(sales["ProductKey"])
        sd = (sales["date"] - self.dates[0]).dt.days.values
        np.add.at(S, (sp, sd), sales["qty"].values)
        np.add.at(L, (sp, sd), 1.0)
        rec = mv["type"].values == 5
        np.add.at(R, (pi[rec], di[rec]), 1.0)
        z = np.zeros((P, 1))
        self.CS, self.CL, self.CR = (np.concatenate([z, np.cumsum(M, axis=1)], axis=1) for M in (S, L, R))
        day = np.arange(D)[None, :]
        self.last_sale = np.maximum.accumulate(np.where(S > 0, day, -1), axis=1)
        self.last_rec = np.maximum.accumulate(np.where(R > 0, day, -1), axis=1)

    def win(self, M, d, k):
        return M[:, d + 1] - M[:, max(0, d + 1 - k)]

    def features(self, d: int) -> pd.DataFrame:
        bal = self.B[:, d]
        s7, s14, s30, s60 = (self.win(self.CS, d, k) for k in (7, 14, 30, 60))
        span = min(30, d + 1)
        demand = np.maximum(s30, 0) / span
        older = np.maximum(s30 - s14, 0) / max(1, min(16, span - 14)) if span > 14 else demand
        lo = max(0, d - 59)
        f = pd.DataFrame({
            "balance": bal, "sold_7d": s7, "sold_14d": s14, "sold_30d": s30, "sold_60d": s60,
            "sale_lines_30d": self.win(self.CL, d, 30),
            "days_since_sale": np.where(self.last_sale[:, d] < 0, 200, d - self.last_sale[:, d]),
            "daily_demand": demand,
            "cover_days": np.minimum(bal / np.maximum(demand, 0.02), 365),
            "demand_trend": (s14 / 14) / np.maximum(older, 0.02),
            "days_since_receipt": np.where(self.last_rec[:, d] < 0, 200, d - self.last_rec[:, d]),
            "receipts_60d": self.win(self.CR, d, 60),
            "neg_share_60d": (self.B[:, lo: d + 1] <= 0).mean(axis=1),
            "min_balance_30d": self.B[:, max(0, d - 29): d + 1].min(axis=1),
        })
        f["demand_trend"] = f["demand_trend"].clip(0, 10)
        return f

    def label(self, d: int) -> np.ndarray:
        return self.Bmin[:, d + 1: d + 1 + STOCK_HORIZON].min(axis=1) <= 0


def _eligible(f: pd.DataFrame) -> np.ndarray:
    return ((f["balance"] > 0) & (f["sold_60d"] > 0)).to_numpy()


def _snapshot_frame(pan: Panels, days: list[int]) -> pd.DataFrame:
    parts = []
    for d in days:
        f = pan.features(d)
        ok = _eligible(f)
        f = f[ok].copy()
        f["y"] = pan.label(d)[ok].astype(int)
        f["day"] = d
        f["p"] = np.flatnonzero(ok)
        parts.append(f)
    return pd.concat(parts, ignore_index=True)


def _pick_threshold(y, p, target_recall):
    prec, rec, thr = precision_recall_curve(y, p)
    ok = np.flatnonzero(rec[:-1] >= target_recall)
    if len(ok) == 0:
        return float(np.quantile(p, 0.5))
    return float(thr[ok[np.argmax(prec[:-1][ok])]])


def _metrics(y, p, thr):
    pred = (p >= thr).astype(int)
    return {"auc": _f(roc_auc_score(y, p), 3), "recall": _f(recall_score(y, pred), 3), "precision": _f(precision_score(y, pred, zero_division=0), 3),
            "f1": _f(f1_score(y, pred), 3), "base_rate": _f(np.mean(y), 3), "n": int(len(y)), "positives": int(np.sum(y)),
            "flagged_pct": _f(pred.mean() * 100, 1)}


def stockout_block(data: dict) -> dict:
    pan = Panels(data)
    last_d = pan.D - 1
    first = 35
    snaps = list(range(first, last_d - STOCK_HORIZON + 1, 7))            # weekly snapshots whose label is fully observed
    df = _snapshot_frame(pan, snaps)
    # time-based split with a gap so label windows never overlap: train | validation | test
    cut_val, cut_test = snaps[int(len(snaps) * 0.55)], snaps[int(len(snaps) * 0.78)]
    tr = df[df["day"] + STOCK_HORIZON < cut_val]
    va = df[(df["day"] >= cut_val) & (df["day"] + STOCK_HORIZON < cut_test)]
    te = df[df["day"] >= cut_test]
    cands = {
        "Random forest": lambda: RandomForestClassifier(n_estimators=250, max_depth=9, min_samples_leaf=6, class_weight="balanced_subsample",
                                                        n_jobs=-1, random_state=SEED),
        "Gradient boosting": lambda: HistGradientBoostingClassifier(max_depth=4, learning_rate=0.06, max_iter=180, l2_regularization=1.0, random_state=SEED),
    }
    board, fitted = {}, {}
    for name, make in cands.items():
        m = make().fit(tr[FEATURES], tr["y"])
        pv = m.predict_proba(va[FEATURES])[:, 1]
        board[name] = {"ap": _f(average_precision_score(va["y"], pv), 3), "auc": _f(roc_auc_score(va["y"], pv), 3)}
        fitted[name] = (m, pv)
    best = max(board, key=lambda k: board[k]["ap"])
    model, pv = fitted[best]
    thr = _pick_threshold(va["y"].values, pv, TARGETS["recall"])
    pt = model.predict_proba(te[FEATURES])[:, 1]
    test_metrics = _metrics(te["y"].values, pt, thr)
    imp = permutation_importance(model, te[FEATURES], te["y"], scoring="average_precision", n_repeats=4, random_state=SEED, n_jobs=1)
    order = np.argsort(imp.importances_mean)[::-1][:8]
    importance = [{"feature": LABELS[FEATURES[i]], "value": _f(max(imp.importances_mean[i], 0), 4)} for i in order]
    # --- refit on everything and score the pharmacy as it is today --------------------------
    final = cands[best]().fit(df[FEATURES], df["y"])
    now = pan.features(last_d)
    ok_now = _eligible(now)
    pr = np.zeros(len(now))
    pr[ok_now] = final.predict_proba(now[ok_now][FEATURES])[:, 1]
    # product / supplier lookups
    pur = data["pur"].sort_values(["date", "DocumentItemId"]).groupby("ProductKey").tail(1).set_index("ProductKey")
    buy = data["pur"][data["pur"]["qty"] > 0].groupby("ProductKey").agg(q=("qty", "sum"), t=("tht", "sum"))
    unit_cost = (buy["t"] / buy["q"]).to_dict()
    products = []
    out_now = (now["balance"] <= 0) & (now["sold_60d"] > 0)
    for i in np.flatnonzero(ok_now | out_now.to_numpy()):
        key = pan.keys[i]
        r = now.iloc[i]
        sup_key = pur["SupplierKey"].get(key, "") if key in pur.index else ""
        sup = data["sup"].get(sup_key, "")
        prob = 1.0 if out_now.iloc[i] else float(pr[i])
        level = "out" if out_now.iloc[i] else ("high" if prob >= max(HIGH_PROB, thr) else ("medium" if prob >= thr else "low"))
        products.append({"key": str(key), "name": data["prod"].get(key, f"Product {key}"), "balance": _f(r["balance"], 0), "daily": _f(r["daily_demand"], 2),
                         "cover": _f(min(r["cover_days"], 99), 1) if r["balance"] > 0 else 0.0, "sold30": _f(r["sold_30d"], 0),
                         "sold60": _f(r["sold_60d"], 0), "last_sale": int(r["days_since_sale"]), "prob": _f(prob, 3), "level": level, "supplier": sup,
                         "email": data["sup_email"].get(sup_key, ""), "cost": _f(unit_cost.get(key, 0), 3)})
    # keep the list relevant: products that really move (>= 2 units in 60 days); one-off items are noise
    products = [p for p in products if (p["sold60"] or 0) >= 2]
    products.sort(key=lambda p: (-p["prob"], -(p["daily"] or 0)))
    counts = {k: sum(1 for p in products if p["level"] == k) for k in ("out", "high", "medium", "low")}
    keep = [p for p in products if p["level"] != "low"] + [p for p in products if p["level"] == "low"][:80]
    return {
        "as_of": str(pan.dates[last_d].date()),
        "threshold": _f(thr, 3), "high_prob": HIGH_PROB,
        "model": best, "leaderboard": board,
        "metrics": test_metrics,
        "targets": {"recall": TARGETS["recall"], "f1": TARGETS["f1"]},
        "importance": importance,
        "dataset": {"rows": int(len(df)), "snapshots": len(snaps), "positive_rate": _f(df["y"].mean(), 3), "train": int(len(tr)), "validation": int(len(va)), "test": int(len(te))},
        "counts": counts,
        "products": keep,
    }



# ------------------------------------------------------------- customer segmentation (RFM)
def segments_block(data: dict) -> dict:
    """K-means (k=3) on log-scaled Recency / Frequency / Monetary of identified customers."""
    s, cust = data["sales"], data["cust"]
    known = cust.index[(cust["IsWalkIn"] != "True") & (cust.index != "-1")]
    s = s[s["ProductKey"].notna() & s["CustomerKey"].isin(known)]
    end = data["sales"]["date"].max()
    g = s.groupby("CustomerKey").agg(last=("date", "max"), freq=("DocumentId", "nunique"), money=("ht", "sum"))
    g = g[g["money"] > 0]
    g["recency"] = (end - g["last"]).dt.days
    X = np.log1p(g[["recency", "freq", "money"]].values)
    Z = StandardScaler().fit_transform(X)
    scan = {}
    for k in range(2, 6):
        km = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(Z)
        scan[k] = _f(silhouette_score(Z, km.labels_), 3)
    km = KMeans(n_clusters=3, n_init=20, random_state=SEED).fit(Z)
    g["cluster"] = km.labels_
    # name the clusters from their centroids: high value + frequent + recent = champions
    score = -km.cluster_centers_[:, 0] + km.cluster_centers_[:, 1] + km.cluster_centers_[:, 2]
    order = np.argsort(score)[::-1]
    names = {int(order[0]): "Champions", int(order[1]): "Regulars", int(order[2]): "At risk / dormant"}
    blurbs = {"Champions": "Buy often, recently and spend the most. Protect and reward them.",
              "Regulars": "Steady mid-value customers. Good targets for cross-selling.",
              "At risk / dormant": "Few orders and a long silence. Worth a reactivation call or offer."}
    g["segment"] = g["cluster"].map(lambda c: names[int(c)])
    xy = PCA(n_components=2, random_state=SEED).fit_transform(Z)
    total = float(g["money"].sum())
    segs = []
    for name in ("Champions", "Regulars", "At risk / dormant"):
        m = g[g["segment"] == name]
        segs.append({"name": name, "customers": int(len(m)), "revenue": _f(m["money"].sum(), 0), "share": _f(m["money"].sum() / total * 100, 1),
                     "recency": _f(m["recency"].median(), 0), "frequency": _f(m["freq"].median(), 0), "avg_money": _f(m["money"].mean(), 0), "text": blurbs[name]})
    rows = []
    for i, (key, r) in enumerate(g.iterrows()):
        rows.append({"name": str(cust.loc[key, "CustomerName"]), "city": str(cust.loc[key, "City"]), "segment": r["segment"], "recency": int(r["recency"]),
                     "frequency": int(r["freq"]), "revenue": _f(r["money"], 0), "x": _f(xy[i, 0], 3), "y": _f(xy[i, 1], 3)})
    rows.sort(key=lambda r: -r["revenue"])
    return {"as_of": str(end.date()), "k": 3, "silhouette": scan[3], "silhouette_scan": scan, "target_silhouette": 0.40, "segments": segs,
            "customers": rows, "n_customers": int(len(g))}


# ----------------------------------------------------------- anomaly detection (DBSCAN)
def _dbscan_flags(X: np.ndarray, quantile=0.96, min_samples=5):
    """DBSCAN with eps chosen automatically from the k-distance curve (so that only a few % of points can be noise)."""
    Z = StandardScaler().fit_transform(X)
    ms = min(min_samples, max(2, len(Z) // 20))
    dist = NearestNeighbors(n_neighbors=ms).fit(Z).kneighbors(Z)[0][:, -1]
    eps = float(np.quantile(dist, quantile))
    labels = DBSCAN(eps=eps, min_samples=ms).fit_predict(Z)
    return labels == -1, eps, ms, Z


def anomalies_block(data: dict) -> dict:
    """The two behaviour cases of the project: (1) unusually large quantity, (2) a regular buyer who stopped buying a product."""
    sales, cust, prod = data["sales"], data["cust"], data["prod"]
    known = cust.index[(cust["IsWalkIn"] != "True") & (cust.index != "-1")]
    s = sales[sales["CustomerKey"].isin(known) & (sales["qty"] > 0)]
    end = sales["date"].max()
    typical = sales[sales["qty"] > 0].groupby("ProductKey")["qty"].median()
    g = s.groupby(["CustomerKey", "ProductKey"]).agg(total=("qty", "sum"), orders=("DocumentId", "nunique"), days=("date", "nunique"),
                                                     first=("date", "min"), last=("date", "max")).reset_index()
    g["avg_q"] = g["total"] / g["orders"]
    g["typ"] = typical.reindex(g["ProductKey"]).values
    g["ratio"] = np.log1p(g["avg_q"]) - np.log1p(g["typ"])
    # ---- case 1: unusual quantity
    f1 = np.column_stack([np.log1p(g["total"]), np.log1p(g["orders"]), g["ratio"]])
    flag1, eps1, ms1, _ = _dbscan_flags(f1)
    big = flag1 & (g["avg_q"].values >= 3 * np.maximum(g["typ"].values, 1))
    c1 = g[big].sort_values("ratio", ascending=False)
    items1 = [{"case": "quantity", "customer": str(cust.loc[r.CustomerKey, "CustomerName"]), "product": prod.get(r.ProductKey, r.ProductKey),
               "detail": f"Bought {r.total:g} units in {r.orders} order(s), about {r.avg_q:.0f} per order; a typical order of this product is {r.typ:g}.",
               "metric": _f(r.avg_q / max(r.typ, 1), 1), "last": str(r.last.date())} for r in c1.head(120).itertuples()]
    # ---- case 2: a regular buyer who stopped
    reg = g[g["days"] >= 3].copy()
    reg["gap"] = ((reg["last"] - reg["first"]).dt.days / (reg["days"] - 1)).clip(lower=1)
    reg["since"] = (end - reg["last"]).dt.days
    reg["late"] = reg["since"] / reg["gap"]
    items2, flag2n, eps2 = [], 0, None
    if len(reg) >= 30:
        f2 = np.column_stack([np.log1p(reg["days"]), np.log1p(reg["gap"]), np.log1p(reg["late"])])
        flag2, eps2, ms2, _ = _dbscan_flags(f2)
        stopped = flag2 & (reg["late"].values >= 3)
        flag2n = int(stopped.sum())
        c2 = reg[stopped].sort_values("late", ascending=False)
        items2 = [{"case": "stopped", "customer": str(cust.loc[r.CustomerKey, "CustomerName"]), "product": prod.get(r.ProductKey, r.ProductKey),
                   "detail": f"Bought on {r.days} different days, about every {r.gap:.0f} days, but nothing for {r.since} days ({r.late:.1f}× the usual gap).",
                   "metric": _f(r.late, 1), "last": str(r.last.date())} for r in c2.head(120).itertuples()]
    return {"as_of": str(end.date()), "method": "DBSCAN",
            "quantity": {"points": int(len(g)), "flagged": int(big.sum()), "rate": _f(big.sum() / max(len(g), 1) * 100, 2), "eps": _f(eps1, 3), "min_samples": ms1, "items": items1},
            "stopped": {"points": int(len(reg)), "flagged": flag2n, "rate": _f(flag2n / max(len(reg), 1) * 100, 2), "eps": _f(eps2, 3) if eps2 else None, "items": items2},
            "target_rate": 5.0}



# ------------------------------------------------------------------ product segmentation
def _unit_costs(data):
    buy = data["pur"][data["pur"]["qty"] > 0].groupby("ProductKey").agg(q=("qty", "sum"), t=("tht", "sum"))
    return (buy["t"] / buy["q"]).to_dict()


def products_block(data: dict) -> dict:
    """K-means on each product's sales activity: volume, number of selling days and recency. k is chosen by silhouette (3-6)."""
    s, prod = data["sales"], data["prod"]
    s = s[(s["qty"] > 0) & (s["date"] >= "2024-10-01")]
    end = data["sales"]["date"].max()
    g = s.groupby("ProductKey").agg(lines=("qty", "size"), qty=("qty", "sum"), rev=("ht", "sum"), days=("date", "nunique"), last=("date", "max"))
    g = g[(g["lines"] >= 3) & (g["rev"] > 0)].copy()
    g["recency"] = (end - g["last"]).dt.days
    recent = s[s["date"] > end - pd.Timedelta(days=60)].groupby("ProductKey")["qty"].sum()
    before = s[(s["date"] <= end - pd.Timedelta(days=60)) & (s["date"] > end - pd.Timedelta(days=120))].groupby("ProductKey")["qty"].sum()
    g["trend"] = np.log1p(recent.reindex(g.index).fillna(0)) - np.log1p(before.reindex(g.index).fillna(0))
    g["price"] = g["rev"] / g["qty"]
    Z = StandardScaler().fit_transform(np.column_stack([np.log1p(g["qty"]), np.log1p(g["days"]), np.log1p(g["recency"])]))
    scan = {k: _f(silhouette_score(Z, KMeans(n_clusters=k, n_init=10, random_state=SEED).fit_predict(Z)), 3) for k in range(3, 7)}
    k = max(scan, key=scan.get)
    g["cluster"] = KMeans(n_clusters=k, n_init=20, random_state=SEED).fit_predict(Z)
    med = g.groupby("cluster")[["qty", "days", "recency", "price", "trend", "rev"]].median()
    names, left = {}, set(med.index)
    for label, col, fn in (("Star products", "qty", "idxmax"), ("Fading products", "recency", "idxmax"), ("Occasional sellers", "qty", "idxmin")):
        if len(left) > 1:
            c = getattr(med.loc[list(left), col], fn)()
            names[c] = label
            left.discard(c)
    for n, c in enumerate(sorted(left)):
        names[c] = "Steady sellers" if n == 0 else f"Steady sellers {n + 1}"
    blurbs = {"Star products": "Sell in large volumes on many days. Never let them run out.", "Fading products": "Sold earlier but quiet for a long time. Check before reordering.",
              "Occasional sellers": "Few units on few days. Order small quantities, only on demand.", "Steady sellers": "Regular, predictable sales. Reorder on a routine."}
    g["segment"] = g["cluster"].map(names)
    xy = PCA(n_components=2, random_state=SEED).fit_transform(Z)
    total = float(g["rev"].sum())
    segs = []
    for c, name in sorted(names.items(), key=lambda kv: -med.loc[kv[0], "qty"]):
        m = g[g["cluster"] == c]
        segs.append({"name": name, "products": int(len(m)), "revenue": _f(m["rev"].sum(), 0), "share": _f(m["rev"].sum() / total * 100, 1), "median_qty": _f(med.loc[c, "qty"], 0),
                     "median_days": _f(med.loc[c, "days"], 0), "median_recency": _f(med.loc[c, "recency"], 0), "median_price": _f(med.loc[c, "price"], 1),
                     "text": blurbs[name.rstrip(" 0123456789")]})
    rows = []
    for i, (key, r) in enumerate(g.iterrows()):
        rows.append({"name": prod.get(key, key), "segment": r["segment"], "qty": _f(r["qty"], 0), "days": int(r["days"]), "recency": int(r["recency"]), "revenue": _f(r["rev"], 0),
                     "price": _f(r["price"], 1), "x": _f(xy[i, 0], 2), "y": _f(xy[i, 1], 2)})
    rows.sort(key=lambda r: -r["revenue"])
    return {"k": int(k), "silhouette": scan[k], "silhouette_scan": scan, "segments": segs, "n_products": int(len(g)), "products": rows[:500],
            "points": [[r["x"], r["y"], r["segment"]] for r in rows[::2]]}


# ------------------------------------------------------- recommendations (association rules)
def recommendations_block(data: dict) -> dict:
    """Pairwise association rules A -> B from sales documents. Thresholds are adaptive: the data is too sparse for a 1 % support."""
    s, prod = data["sales"], data["prod"]
    s = s[s["qty"] > 0]
    baskets = s.groupby("DocumentId")["ProductKey"].agg(lambda x: sorted(set(x)))
    N = len(baskets)
    single = collections.Counter(p for items in baskets for p in items)
    pairs = collections.Counter(c for items in baskets if 2 <= len(items) <= 25 for c in itertools.combinations(items, 2))
    MIN_COUNT, MIN_CONF, MIN_LIFT = 3, 0.20, 2.0
    rules = []
    for (a, b), n in pairs.items():
        if n < MIN_COUNT:
            continue
        for x, y in ((a, b), (b, a)):
            conf = n / single[x]
            lift = conf / (single[y] / N)
            if conf >= MIN_CONF and lift >= MIN_LIFT:
                rules.append({"a": prod.get(x, x), "b": prod.get(y, y), "count": int(n), "support": n / N, "confidence": conf, "lift": lift, "score": conf * math.log(1 + n) * math.log(1 + lift)})
    rules.sort(key=lambda r: -r["score"])
    keep = rules[:400]
    for r in keep:
        r["support"], r["confidence"], r["lift"] = _f(r["support"] * 100, 3), _f(r["confidence"], 2), _f(r["lift"], 0)
        r.pop("score")
    multi = sum(1 for items in baskets if len(items) >= 2)
    return {"transactions": int(N), "multi_item": int(multi), "pairs_seen": len(pairs), "pairs_repeated": int(sum(v >= MIN_COUNT for v in pairs.values())),
            "rules_total": len(rules), "thresholds": {"count": MIN_COUNT, "confidence": MIN_CONF, "lift": MIN_LIFT}, "max_support_pct": _f(max((r["support"] for r in keep), default=0), 3), "rules": keep}


# -------------------------------------------- suspicious purchasing pattern detection (optional)
MEDICAL = re.compile(r"\b(COMP|COMPRIM|CPR|GEL|GELULE|CAPS|SIROP|SOL|AMP|AMPOULE|INJ|SUPPO|SACHET|GOUTTE|SPRAY|SOLUTION)", re.I)


def suspicious_block(data: dict) -> dict:
    """DBSCAN on purchase frequency, quantity, repeated same-day purchases and shortest interval per customer-product pair."""
    sales, cust, prod = data["sales"], data["cust"], data["prod"]
    known = cust.index[(cust["IsWalkIn"] != "True") & (cust.index != "-1")]
    s = sales[sales["CustomerKey"].isin(known) & (sales["qty"] > 0)]
    g = s.groupby(["CustomerKey", "ProductKey"]).agg(orders=("DocumentId", "nunique"), days=("date", "nunique"), qty=("qty", "sum")).reset_index()
    gaps = s.groupby(["CustomerKey", "ProductKey"])["date"].apply(lambda d: (lambda u: np.diff(u.values).astype("timedelta64[D]").astype(int).min() if len(u) > 1 else 365)(d.drop_duplicates().sort_values()))
    g["min_gap"] = gaps.values
    g["repeats"] = g["orders"] - g["days"]
    g["avg_q"] = g["qty"] / g["orders"]
    F = {"purchase frequency": np.log1p(g["orders"]), "total quantity": np.log1p(g["qty"]), "repeated same-day purchases": np.log1p(g["repeats"]),
         "quantity per purchase": np.log1p(g["avg_q"]), "very short intervals": -np.log1p(g["min_gap"])}
    X = np.column_stack(list(F.values()))
    flag, eps, ms, Z = _dbscan_flags(X)
    med = np.median(X, axis=0)
    mad = np.maximum(np.median(np.abs(X - med), axis=0) * 1.4826, X.std(axis=0) * 0.5 + 1e-6)   # floor: many features are constant for most pairs
    rz = (X - med) / mad
    items = []
    for i in np.flatnonzero(flag):
        r = g.iloc[i]
        top = list(F.keys())[int(np.argmax(rz[i]))]
        name = prod.get(r["ProductKey"], r["ProductKey"])
        items.append({"customer": str(cust.loc[r["CustomerKey"], "CustomerName"]), "product": name, "reason": top, "medical": bool(MEDICAL.search(name)),
                      "detail": f"{int(r['orders'])} orders on {int(r['days'])} days, {r['qty']:.0f} units in total ({r['avg_q']:.0f} per order), "
                                f"{int(r['repeats'])} repeated same-day purchase(s), shortest gap {int(r['min_gap']) if r['min_gap'] < 365 else 'n/a'} days.",
                      "metric": _f(float(np.max(rz[i])), 1), "orders": int(r["orders"]), "qty": _f(r["qty"], 0)})
    items.sort(key=lambda r: (-int(r["medical"]), -r["metric"]))
    return {"points": int(len(g)), "flagged": int(len(items)), "rate": _f(len(items) / max(len(g), 1) * 100, 2), "eps": _f(eps, 3),
            "medical_flagged": int(sum(r["medical"] for r in items)), "items": items[:200], "excluded_note": "Walk-in sales have no customer identity and are not included."}


# ---------------------------------------------------------------------------- driver
def train_all() -> dict:
    t0 = time.time()
    data = load()
    fp = fingerprint()
    res = {"forecast": forecast_block(data), "stockout": stockout_block(data), "segments": segments_block(data), "anomalies": anomalies_block(data),
           "products": products_block(data), "recs": recommendations_block(data), "suspicious": suspicious_block(data)}
    res["meta"] = {"fingerprint": fp, "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "seconds": _f(time.time() - t0, 1), "sales_rows": int(len(data["sales"])), "movements": int(len(data["mv"])),
                   "products": int(len(data["prod"]))}
    ART_DIR.mkdir(parents=True, exist_ok=True)
    tmp = RESULTS.with_suffix(".tmp")
    tmp.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, RESULTS)
    return res
