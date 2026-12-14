"""Glue between the web pages and the ML engine: caching + automatic (re)training in the background."""
import json
import threading
import traceback

from . import engine

_lock = threading.Lock()
_state = {"training": False, "error": None}
_cache = {"mtime": None, "data": None}


def load_results():
    """Parsed results.json (cached until the file changes), or None."""
    try:
        mtime = engine.RESULTS.stat().st_mtime_ns
    except FileNotFoundError:
        return None
    if _cache["mtime"] != mtime:
        try:
            _cache["data"] = json.loads(engine.RESULTS.read_text(encoding="utf-8"))
            _cache["mtime"] = mtime
        except (OSError, ValueError):
            return None
    return _cache["data"]


def is_stale(res=None):
    res = res if res is not None else load_results()
    return res is None or res.get("meta", {}).get("fingerprint") != engine.fingerprint()


def _run():
    try:
        engine.train_all()
    except Exception as exc:                      # surfaced on the AI Lab page instead of crashing a request
        _state["error"] = f"{type(exc).__name__}: {exc}"
        traceback.print_exc()
    finally:
        _state["training"] = False


def ensure_fresh(force=False):
    """Start training in a background thread when results are missing, outdated or forced."""
    if not engine.data_available():
        return False
    if not force and not is_stale():
        return False
    with _lock:
        if _state["training"]:
            return False
        _state["training"], _state["error"] = True, None
        threading.Thread(target=_run, daemon=True, name="pharma-ml-train").start()
    return True


def status():
    res = load_results()
    if not engine.data_available():
        return {"state": "no_data"}
    if _state["training"]:
        return {"state": "training", "has_results": res is not None}
    if _state["error"]:
        return {"state": "error", "error": _state["error"], "has_results": res is not None}
    return {"state": "ready" if res else "missing", "stale": is_stale(res), "has_results": res is not None,
            "trained_at": res["meta"]["trained_at"] if res else None}


def urgent_products(res, limit=8):
    """Products that are out or about to run out AND sell fast: what the pharmacist should look at first."""
    if not res:
        return [], 0
    rows = [p for p in res["stockout"]["products"] if p["level"] in ("out", "high") and (p["daily"] or 0) >= 1.0]
    rows.sort(key=lambda p: (-(p["daily"] or 0), -p["prob"]))
    return rows[:limit], len(rows)


def reorder_qty(p, lead, cover):
    need = (p["daily"] or 0) * (lead + cover) - max(p["balance"] or 0, 0)
    return max(0, int(-(-need // 1)))             # ceil


def build_orders(res, lead=7, cover=14, levels=("out", "high"), min_daily=0.1):
    """{supplier: {"email", "lines": [...], "units", "cost"}} for every product that needs reordering."""
    orders = {}
    for p in (res["stockout"]["products"] if res else []):
        if p["level"] not in levels or (p["daily"] or 0) < min_daily:
            continue
        q = reorder_qty(p, lead, cover)
        if q <= 0:
            continue
        o = orders.setdefault(p["supplier"] or "", {"email": p.get("email", ""), "lines": [], "units": 0, "cost": 0.0})
        o["lines"].append({**p, "qty": q})
        o["units"] += q
        o["cost"] += q * (p.get("cost") or 0)
    return orders
