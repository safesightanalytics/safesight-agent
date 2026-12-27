"""Deterministic mock / scripted backend (runs with zero API keys).

Exercises the exact same tool-calling loop, sandbox, trajectory recorder, and grader
as real LLM backends on both SEC/CVE research tasks and CVE-Fix coding tasks.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from .base import AssistantTurn, LLMBackend, ToolCallRequest


class MockBackend(LLMBackend):
    provider_name = "mock"

    def __init__(self, model: str = "scripted-v1", mode: str = "scripted") -> None:
        super().__init__(model=model, timeout=30)
        if mode not in ("scripted", "gold"):
            raise ValueError(f"Unsupported mock mode: {mode!r} (use 'scripted' or 'gold')")
        self.mode = mode

    def start_conversation(
        self,
        system_prompt: str,
        user_prompt: str,
        tool_schemas: Dict[str, List[Dict[str, Any]]],
        task: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        task = task or {}
        is_cve_fix = "instance_id" in task and "problem_statement" in task
        return {
            "task": task,
            "env": "cve-fix" if is_cve_fix else "research",
            "step": 0,
            "obs": [],
            "vars": {},
        }

    def append_tool_results(self, state: Dict[str, Any], results: List[Dict[str, Any]]) -> None:
        state["obs"].extend(results)

    def next_turn(self, state: Dict[str, Any]) -> AssistantTurn:
        if state["env"] == "cve-fix":
            return self._next_cve_fix_turn(state)
        return self._next_research_turn(state)

    def _next_cve_fix_turn(self, state: Dict[str, Any]) -> AssistantTurn:
        step = state["step"]
        state["step"] += 1
        task = state["task"]
        src_files = task.get("src_files") or []
        first_file = src_files[0] if src_files else ""

        if step == 0:
            return AssistantTurn(
                text="Listing repository files to locate the vulnerable component.",
                tool_calls=[ToolCallRequest(id="m_0", name="list_files", arguments={"path": ".", "max_depth": 2})],
            )
        if step == 1 and first_file:
            return AssistantTurn(
                text=f"Reading candidate source file {first_file}.",
                tool_calls=[ToolCallRequest(id="m_1", name="read_file", arguments={"path": first_file, "start_line": 1, "end_line": 60})],
            )
        if step == 2:
            if self.mode == "gold" and task.get("source_patch"):
                patch_b64 = __import__("base64").b64encode(task["source_patch"].encode("utf-8")).decode("ascii")
                cmd = f"python3 -c \"import base64, pathlib; pathlib.Path('.tmp_fix.patch').write_bytes(base64.b64decode('{patch_b64}'))\" && git apply --whitespace=nowarn .tmp_fix.patch && rm -f .tmp_fix.patch"
                return AssistantTurn(
                    text="Applying verified fix patch in sandbox.",
                    tool_calls=[ToolCallRequest(id="m_2", name="run_shell", arguments={"command": cmd, "timeout": 30})],
                )
            return AssistantTurn(
                text="Checking repository git status before submitting.",
                tool_calls=[ToolCallRequest(id="m_2", name="run_shell", arguments={"command": "git status --short", "timeout": 15})],
            )
        if step == 3:
            return AssistantTurn(
                text="Reviewing current git diff.",
                tool_calls=[ToolCallRequest(id="m_3", name="git_diff", arguments={})],
            )
        return AssistantTurn(
            text="Submitting final patch.",
            tool_calls=[ToolCallRequest(id="m_4", name="submit_patch", arguments={"summary": f"Mock ({self.mode}) completion for {task.get('instance_id', '')}"})],
        )

    def _next_research_turn(self, state: Dict[str, Any]) -> AssistantTurn:
        task = state["task"]
        fam = task.get("task_family", "")
        p = task.get("params") or {}
        step = state["step"]
        state["step"] += 1
        obs = [item["output"] for item in state["obs"]]

        def tc(name: str, args: Dict[str, Any]) -> AssistantTurn:
            return AssistantTurn(
                text=f"Calling {name} for {fam}.",
                tool_calls=[ToolCallRequest(id=f"m_{step}", name=name, arguments=args)],
            )

        def done(answer: Dict[str, Any]) -> AssistantTurn:
            return AssistantTurn(text=json.dumps(answer, ensure_ascii=False), tool_calls=[])

        if fam == "sec_item_search_by_month":
            if step == 0:
                args: Dict[str, Any] = {
                    "item": p["item"],
                    "date_from": p["date_from"],
                    "date_to": p["date_to"],
                    "limit": 100,
                }
                if p.get("sector"):
                    args["sector"] = p["sector"]
                return tc("search_filings", args)
            ciks = sorted({r["cik"] for r in obs[-1].get("results", [])})
            return done({"company_count": len(ciks), "ciks": ciks})

        if fam == "sec_compare_10k_dates":
            if step == 0:
                return tc("search_filings", {"cik": p["cik_a"], "form": "10-K", "limit": 5})
            if step == 1:
                return tc("search_filings", {"cik": p["cik_b"], "form": "10-K", "limit": 5})
            if step == 2:
                oa, ob = obs[0], obs[1]
                da = next((x["filing_date"] for x in oa["results"] if x["form_type"] == "10-K"), oa["results"][0]["filing_date"])
                db = next((x["filing_date"] for x in ob["results"] if x["form_type"] == "10-K"), ob["results"][0]["filing_date"])
                state["vars"]["da"], state["vars"]["db"] = da, db
                return tc("date_diff", {"date_a": da, "date_b": db})
            da, db = state["vars"]["da"], state["vars"]["db"]
            dd = obs[-1]
            later_cik, later_date, earlier_date = (p["cik_a"], da, db) if da > db else (p["cik_b"], db, da)
            return done({"later_cik": later_cik, "later_date": later_date, "earlier_date": earlier_date, "days_apart": dd["abs_days"]})

        if fam == "sec_financial_comparison":
            if step == 0:
                return tc("search_filings", {"cik": p["cik_a"], "form": "10-K", "limit": 5})
            if step == 1:
                acc = next((x["accession_number"] for x in obs[0]["results"] if x["form_type"] == "10-K"), obs[0]["results"][0]["accession_number"])
                return tc("get_filing", {"accession_number": acc})
            if step == 2:
                return tc("search_filings", {"cik": p["cik_b"], "form": "10-K", "limit": 5})
            if step == 3:
                acc = next((x["accession_number"] for x in obs[2]["results"] if x["form_type"] == "10-K"), obs[2]["results"][0]["accession_number"])
                return tc("get_filing", {"accession_number": acc})
            if step == 4:
                fa, fb = obs[1], obs[3]
                return tc("calculator", {"expression": f"abs({fa['revenue']} - {fb['revenue']})"})
            fa, fb, calc = obs[1], obs[3], obs[4]
            higher_cik = p["cik_a"] if fa["revenue"] > fb["revenue"] else p["cik_b"]
            return done({
                "higher_revenue_cik": higher_cik,
                "revenue_diff_usd": round(calc["result"], 2),
                "profitability_a": fa["profitability"],
                "profitability_b": fb["profitability"],
            })

        if fam == "sec_company_activity_summary":
            if step == 0:
                return tc("search_filings", {"cik": p["cik"], "date_from": p["date_from"], "date_to": p["date_to"], "limit": 100})
            if step == 1:
                latest = obs[0]["results"][0]
                return tc("get_filing", {"accession_number": latest["accession_number"]})
            results = obs[0].get("results", [])
            f8k = sum(1 for r in results if r["form_type"].startswith("8-K"))
            latest = results[0]
            detail = obs[1]
            return done({
                "total_filings": obs[0]["total_matches"],
                "form_8k_count": f8k,
                "latest_accession": latest["accession_number"],
                "latest_event_category": detail["event_category"],
            })

        if fam == "sec_risk_and_ratio":
            if step == 0:
                return tc("search_filings", {"cik": p["cik"], "form": "10-K", "limit": 5})
            if step == 1:
                acc = next((x["accession_number"] for x in obs[0]["results"] if x["form_type"] == "10-K"), obs[0]["results"][0]["accession_number"])
                state["vars"]["acc"] = acc
                return tc("get_filing", {"accession_number": acc})
            if step == 2:
                d = obs[1]
                return tc("calculator", {"expression": f"{d['net_income']} / {d['revenue']}"})
            d, calc = obs[1], obs[2]
            return done({
                "accession_number": state["vars"]["acc"],
                "net_profit_margin": round(calc["result"], 4),
                "risk_tag": d["risk_tag"],
                "sentiment_label": d["sentiment_label"],
            })

        if fam == "cve_kev_dossier":
            if step == 0:
                return tc("get_cve", {"cve_id": p["cve_id"]})
            if step == 1:
                return tc("get_cwe", {"cwe_id": obs[0]["primary_cwe"]})
            if step == 2:
                return tc("kev_lookup", {"cve_id": p["cve_id"]})
            cve_info, cwe_info, kev_info = obs[0], obs[1], obs[2]
            return done({
                "primary_cwe": cve_info["primary_cwe"],
                "cwe_group": cwe_info.get("cwe_group", cve_info["cwe_group"]),
                "cvss_severity": cve_info["cvss_severity"],
                "cvss_base_score": round(float(cve_info["cvss_base_score"]), 1),
                "in_kev": bool(kev_info["in_kev"]),
                "kev_due_date": kev_info["kev_due_date"],
            })

        if fam == "cve_vendor_kev_quarter_count":
            if step == 0:
                return tc("search_cves", {
                    "vendor": p["vendor"],
                    "kev_only": True,
                    "kev_date_from": p["kev_date_from"],
                    "kev_date_to": p["kev_date_to"],
                    "limit": 100,
                })
            cids = sorted({r["cve_id"] for r in obs[0].get("results", [])})
            return done({"kev_count": len(cids), "cve_ids": cids})

        if fam == "cve_cwe_severity_comparison":
            if step == 0:
                return tc("get_cve", {"cve_id": p["cve_a"]})
            if step == 1:
                return tc("get_cve", {"cve_id": p["cve_b"]})
            if step == 2:
                return tc("calculator", {"expression": f"abs({obs[0]['cvss_base_score']} - {obs[1]['cvss_base_score']})"})
            if step == 3:
                return tc("date_diff", {"date_a": obs[0]["published_date"], "date_b": obs[1]["published_date"]})
            ca, cb, diff, dd = obs[0], obs[1], obs[2], obs[3]
            return done({
                "score_a": round(float(ca["cvss_base_score"]), 1),
                "score_b": round(float(cb["cvss_base_score"]), 1),
                "cwe_group_a": ca["cwe_group"],
                "cwe_group_b": cb["cwe_group"],
                "cvss_score_diff": round(diff["result"], 1),
                "published_days_apart": dd["abs_days"],
            })

        if fam == "cve_kev_response_window":
            if step == 0:
                return tc("get_cve", {"cve_id": p["cve_id"]})
            if step == 1:
                return tc("kev_lookup", {"cve_id": p["cve_id"]})
            if step == 2:
                return tc("date_diff", {"date_a": obs[1]["kev_date_added"], "date_b": obs[1]["kev_due_date"]})
            cve_info, kev_info, dd = obs[0], obs[1], obs[2]
            return done({
                "vendor": cve_info["vendor"],
                "kev_date_added": kev_info["kev_date_added"],
                "kev_due_date": kev_info["kev_due_date"],
                "remediation_window_days": dd["days"],
                "kev_ransomware_use": kev_info["kev_ransomware_use"],
            })

        if fam == "cross_vendor_cyber_profile":
            if step == 0:
                return tc("search_filings", {"cik": p["cik"], "form": "10-K", "limit": 5})
            if step == 1:
                acc = next((x["accession_number"] for x in obs[0]["results"] if x["form_type"] == "10-K"), obs[0]["results"][0]["accession_number"])
                return tc("get_filing", {"accession_number": acc})
            if step == 2:
                return tc("search_filings", {"cik": p["cik"], "form": "8-K", "date_from": p["date_from"], "date_to": p["date_to"], "limit": 100})
            if step == 3:
                return tc("search_cves", {"vendor": p["vendor"], "severity": "critical", "date_from": p["date_from"], "date_to": p["date_to"], "limit": 100})
            if step == 4:
                return tc("search_cves", {"vendor": p["vendor"], "severity": "high", "date_from": p["date_from"], "date_to": p["date_to"], "limit": 100})
            if step == 5:
                return tc("search_cves", {"vendor": p["vendor"], "kev_only": True, "date_from": p["date_from"], "date_to": p["date_to"], "limit": 100})
            f10k, s8k, ccrit, chigh, ckev = obs[1], obs[2], obs[3], obs[4], obs[5]
            return done({
                "form_8k_count": s8k["total_matches"],
                "latest_10k_revenue_usd": round(float(f10k["revenue"]), 2),
                "critical_and_high_cves": ccrit["total_matches"] + chigh["total_matches"],
                "kev_cves_published": ckev["total_matches"],
            })

        return done({})
