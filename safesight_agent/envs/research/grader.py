"""Automatic grader for SEC/CVE agent tasks (exact/normalized, numeric tolerance, set F1, structured dict)."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional


def normalize_text(val: Any) -> str:
    if val is None:
        return ""
    s = str(val).strip().lower()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"[,.;:]+$", "", s)
    return s


def _to_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(",", "").replace("$", "").replace("%", "")
    try:
        return float(s)
    except ValueError:
        return None


def score_exact(gold: Any, pred: Any) -> float:
    return 1.0 if normalize_text(gold) == normalize_text(pred) else 0.0


def score_bool(gold: Any, pred: Any) -> float:
    def to_b(x: Any) -> Optional[bool]:
        if isinstance(x, bool):
            return x
        s = normalize_text(x)
        if s in ("true", "yes", "1"):
            return True
        if s in ("false", "no", "0"):
            return False
        return None
    gb, pb = to_b(gold), to_b(pred)
    return 1.0 if (gb is not None and gb == pb) else 0.0


def score_numeric(gold: Any, pred: Any, abs_tol: float = 1e-4, rel_tol: float = 1e-3) -> float:
    g = _to_float(gold)
    p = _to_float(pred)
    if g is None or p is None:
        return 0.0
    diff = abs(g - p)
    if diff <= abs_tol or diff <= rel_tol * max(abs(g), 1.0):
        return 1.0
    return 0.0


def score_set_f1(gold: Any, pred: Any) -> float:
    if isinstance(gold, str):
        g_set = {normalize_text(x) for x in re.split(r"[,;\n]+", gold) if normalize_text(x)}
    else:
        g_set = {normalize_text(x) for x in (gold or []) if normalize_text(x)}

    if isinstance(pred, str):
        p_set = {normalize_text(x) for x in re.split(r"[,;\n]+", pred) if normalize_text(x)}
    elif isinstance(pred, (list, set, tuple)):
        p_set = {normalize_text(x) for x in pred if normalize_text(x)}
    else:
        p_set = set()

    if not g_set and not p_set:
        return 1.0
    if not g_set or not p_set:
        return 0.0
    inter = len(g_set & p_set)
    if inter == 0:
        return 0.0
    prec = inter / len(p_set)
    rec = inter / len(g_set)
    return round(2 * prec * rec / (prec + rec), 6)


def grade_prediction(task: Dict[str, Any], prediction: Any) -> Dict[str, Any]:
    """Grade a prediction against task['gold_answer'] using task['grading_spec']."""
    gold = task["gold_answer"]
    spec = task.get("grading_spec") or {"type": "exact"}
    gtype = spec.get("type", "exact")

    if isinstance(prediction, str):
        s = prediction.strip()
        if (s.startswith("{") and s.endswith("}")) or (s.startswith("[") and s.endswith("]")):
            try:
                prediction = json.loads(s)
            except json.JSONDecodeError:
                pass

    if gtype == "exact":
        sc = score_exact(gold, prediction)
        return {"passed": sc >= 1.0, "score": sc, "details": {"type": "exact"}}

    if gtype == "numeric":
        sc = score_numeric(
            gold,
            prediction,
            abs_tol=float(spec.get("abs_tol", 1e-4)),
            rel_tol=float(spec.get("rel_tol", 1e-3)),
        )
        return {"passed": sc >= 1.0, "score": sc, "details": {"type": "numeric"}}

    if gtype == "set_f1":
        sc = score_set_f1(gold, prediction)
        thresh = float(spec.get("pass_threshold", 0.999))
        return {"passed": sc >= thresh, "score": sc, "details": {"type": "set_f1"}}

    if gtype == "structured_dict":
        if not isinstance(prediction, dict):
            return {"passed": False, "score": 0.0, "details": {"error": "prediction_not_dict"}}
        fields = spec.get("fields") or {}
        if not fields:
            fields = {k: {"type": "exact"} for k in gold.keys()}
        per_field: Dict[str, float] = {}
        for k, fspec in fields.items():
            ft = fspec.get("type", "exact")
            gv = gold.get(k)
            pv = prediction.get(k)
            if k not in prediction:
                per_field[k] = 0.0
            elif ft == "numeric":
                per_field[k] = score_numeric(
                    gv, pv,
                    abs_tol=float(fspec.get("abs_tol", 1e-4)),
                    rel_tol=float(fspec.get("rel_tol", 1e-3)),
                )
            elif ft == "set_f1":
                per_field[k] = score_set_f1(gv, pv)
            elif ft == "bool":
                per_field[k] = score_bool(gv, pv)
            else:
                per_field[k] = score_exact(gv, pv)
        mean_score = round(sum(per_field.values()) / max(len(per_field), 1), 6)
        thresh = float(spec.get("pass_threshold", 0.999))
        return {
            "passed": mean_score >= thresh,
            "score": mean_score,
            "details": {"type": "structured_dict", "fields": per_field},
        }

    return {"passed": False, "score": 0.0, "details": {"error": f"unknown_grading_type:{gtype}"}}


def grade_predictions_file(tasks_path: str, predictions_path: str) -> Dict[str, Any]:
    tasks: Dict[str, Dict[str, Any]] = {}
    with open(tasks_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                t = json.loads(line)
                tasks[t["task_id"]] = t

    total = 0
    passed = 0
    score_sum = 0.0
    by_family: Dict[str, Dict[str, Any]] = {}
    missing_task_ids: List[str] = []

    with open(predictions_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            tid = row.get("task_id")
            if tid not in tasks:
                missing_task_ids.append(str(tid))
                continue
            t = tasks[tid]
            pred = row.get("prediction", row.get("final_answer"))
            res = grade_prediction(t, pred)
            total += 1
            score_sum += res["score"]
            if res["passed"]:
                passed += 1
            fam = t.get("task_family", "unknown")
            if fam not in by_family:
                by_family[fam] = {"total": 0, "passed": 0, "score_sum": 0.0}
            by_family[fam]["total"] += 1
            by_family[fam]["score_sum"] += res["score"]
            if res["passed"]:
                by_family[fam]["passed"] += 1

    fam_summary = {
        fam: {
            "total": v["total"],
            "passed": v["passed"],
            "pass_rate": round(v["passed"] / max(v["total"], 1), 4),
            "avg_score": round(v["score_sum"] / max(v["total"], 1), 4),
        }
        for fam, v in sorted(by_family.items())
    }
    return {
        "total_graded": total,
        "passed": passed,
        "pass_rate": round(passed / max(total, 1), 4),
        "avg_score": round(score_sum / max(total, 1), 4),
        "missing_task_ids": len(missing_task_ids),
        "by_family": fam_summary,
    }
