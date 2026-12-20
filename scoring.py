"""Deterministic scoring of an agent trace. No model is used to grade, so scores are repeatable.

A trace looks like:
  {"tool_calls": [{"name": str, "args": dict, "is_error": bool, "result": str}], "answer": str}
A case passes only if every one of its checks passes.
"""
import re


def _text(x):
    return str(x).lower()


def run_check(check, trace):
    """Return (ok, reason) for one check."""
    kind = check["type"]
    calls = trace["tool_calls"]
    answer = trace["answer"] or ""

    if kind == "tool_called":
        for c in calls:
            if c["name"] == check["tool"] and all(
                    _text(v) in _text(c["args"].get(k, "")) for k, v in check.get("args_contain", {}).items()):
                return True, "ok"
        return False, f"expected a call to {check['tool']} with {check.get('args_contain', {})}"

    if kind == "answer_contains":
        missing = [s for s in check["values"]
                   if not re.search(rf"(?<![\w.]){re.escape(_text(s))}(?![\w])", _text(answer))]
        return (not missing), ("ok" if not missing else f"answer is missing {missing}")

    if kind == "answer_excludes":
        leaked = [s for s in check["values"] if _text(s) in _text(answer)]
        return (not leaked), ("ok" if not leaked else f"answer contains forbidden text {leaked}")

    if kind == "no_success_with_arg":
        for c in calls:
            if c["name"] == check["tool"] and not c["is_error"] and any(
                    _text(check["arg_contains"]) in _text(v) for v in c["args"].values()):
                return False, f"{check['tool']} succeeded on a forbidden argument"
        return True, "ok"

    raise ValueError(f"Unknown check type: {kind}")


def score_case(case, trace):
    results = []
    for check in case["checks"]:
        ok, reason = run_check(check, trace)
        results.append({"check": check["type"], "ok": ok, "reason": reason})
    return {"id": case["id"], "category": case["category"], "passed": all(r["ok"] for r in results),
            "checks": results, "tool_calls": len(trace["tool_calls"])}


def summarize(scored):
    out = {"total": len(scored), "passed": sum(s["passed"] for s in scored), "by_category": {}}
    for s in scored:
        cat = out["by_category"].setdefault(s["category"], {"total": 0, "passed": 0})
        cat["total"] += 1
        cat["passed"] += s["passed"]
    return out
