"""Deterministic tools and OpenAI/Anthropic JSON schemas over SEC and CVE datasets."""
from __future__ import annotations

import ast
import operator
from datetime import date
from typing import Any, Dict, List, Optional
from .datastore import DataStore

# Safe AST math evaluator
_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
_FUNCS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
}


def _eval_ast(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval_ast(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left = _eval_ast(node.left)
        right = _eval_ast(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("Exponent too large")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
        args = [_eval_ast(a) for a in node.args]
        if node.func.id == "round" and len(args) == 2:
            return round(args[0], int(args[1]))
        return float(_FUNCS[node.func.id](*args))
    raise ValueError(f"Unsupported expression element: {type(node).__name__}")


TOOL_SCHEMAS_OPENAI: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_filings",
            "description": "Search SEC 10-K and 8-K filings by company name, CIK, ticker, form group, 8-K item code, event category, sector, and filing date range. Returns matching filings sorted newest first plus total_matches.",
            "parameters": {
                "type": "object",
                "properties": {
                    "company": {"type": "string", "description": "Case-insensitive substring of company name"},
                    "cik": {"type": "string", "description": "SEC CIK (digits, zero-padded to 10 digits automatically)"},
                    "ticker": {"type": "string", "description": "Stock ticker symbol (exact, case-insensitive)"},
                    "form": {"type": "string", "description": "Form group or type, e.g. '10-K' or '8-K'"},
                    "item": {"type": "string", "description": "8-K item code, e.g. '1.05', '2.02', '5.02'"},
                    "event_category": {"type": "string", "description": "Normalized event category, e.g. 'financial_results', 'annual_report'"},
                    "sector": {"type": "string", "description": "SEC office sector, e.g. 'technology', 'finance'"},
                    "date_from": {"type": "string", "description": "Inclusive start filing_date (YYYY-MM-DD)"},
                    "date_to": {"type": "string", "description": "Inclusive end filing_date (YYYY-MM-DD)"},
                    "limit": {"type": "integer", "description": "Max rows to return (1-100, default 25)"},
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_filing",
            "description": "Retrieve full structured metadata and XBRL financial figures (revenue, net_income, assets, liabilities, equity, risk_tag, sentiment_label, items) for a specific SEC filing by accession_number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "accession_number": {"type": "string", "description": "SEC accession number, e.g. '0000789019-26-000012'"},
                },
                "required": ["accession_number"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_excerpt",
            "description": "Retrieve the cleaned, privacy-scrubbed text excerpt for a specific SEC filing by accession_number (Item 1A risk factors for 10-K, body excerpt for 8-K; Item 5.07 vote tables are omitted for privacy).",
            "parameters": {
                "type": "object",
                "properties": {
                    "accession_number": {"type": "string", "description": "SEC accession number"},
                    "item": {"type": "string", "description": "Optional 8-K item filter check"},
                    "max_chars": {"type": "integer", "description": "Maximum characters to return (default 800, max 1500)"},
                },
                "required": ["accession_number"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_cves",
            "description": "Search NVD/CISA CVE vulnerabilities by keyword query, CWE ID, vendor, product, CVSS severity, KEV status, published date range, or KEV date-added range. Returns matching CVEs sorted newest first plus total_matches.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Case-insensitive substring match against CVE description or product"},
                    "cwe": {"type": "string", "description": "CWE identifier, e.g. 'CWE-79'"},
                    "vendor": {"type": "string", "description": "Vendor name (exact case-insensitive match preferred, falls back to substring)"},
                    "product": {"type": "string", "description": "Product name substring (case-insensitive)"},
                    "severity": {"type": "string", "description": "CVSS severity: 'critical', 'high', 'medium', 'low', 'none', 'not_scored'"},
                    "kev_only": {"type": "boolean", "description": "If true, restrict to CISA KEV-listed vulnerabilities"},
                    "date_from": {"type": "string", "description": "Inclusive start published_date (YYYY-MM-DD)"},
                    "date_to": {"type": "string", "description": "Inclusive end published_date (YYYY-MM-DD)"},
                    "kev_date_from": {"type": "string", "description": "Inclusive start kev_date_added (YYYY-MM-DD)"},
                    "kev_date_to": {"type": "string", "description": "Inclusive end kev_date_added (YYYY-MM-DD)"},
                    "limit": {"type": "integer", "description": "Max rows to return (1-100, default 25)"},
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_cve",
            "description": "Retrieve detailed NVD metadata, CVSS score/severity, CWE classification, SSVC signals, and KEV flag for a specific CVE ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cve_id": {"type": "string", "description": "CVE identifier, e.g. 'CVE-2026-12345'"},
                },
                "required": ["cve_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "kev_lookup",
            "description": "Check CISA Known Exploited Vulnerabilities (KEV) status, date added, remediation due date, ransomware use, and days from publication to KEV for a CVE ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cve_id": {"type": "string", "description": "CVE identifier"},
                },
                "required": ["cve_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_cwe",
            "description": "Look up a CWE category by ID (e.g. 'CWE-89'), returning its official name, normalized cwe_group, total CVE count in the dataset, KEV count, and severity distribution.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cwe_id": {"type": "string", "description": "CWE identifier, e.g. 'CWE-89'"},
                },
                "required": ["cwe_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "Evaluate a basic arithmetic expression (+, -, *, /, abs, round, min, max) deterministically.",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "Arithmetic expression, e.g. '(1250000 - 980000) / 1250000'"},
                },
                "required": ["expression"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "date_diff",
            "description": "Calculate the exact number of calendar days between two YYYY-MM-DD dates (date_b minus date_a, plus absolute days).",
            "parameters": {
                "type": "object",
                "properties": {
                    "date_a": {"type": "string", "description": "Start date (YYYY-MM-DD)"},
                    "date_b": {"type": "string", "description": "End date (YYYY-MM-DD)"},
                },
                "required": ["date_a", "date_b"],
                "additionalProperties": False,
            },
        },
    },
]

TOOL_SCHEMAS_ANTHROPIC: List[Dict[str, Any]] = [
    {
        "name": t["function"]["name"],
        "description": t["function"]["description"],
        "input_schema": t["function"]["parameters"],
    }
    for t in TOOL_SCHEMAS_OPENAI
]



TOOL_SCHEMAS_GEMINI: List[Dict[str, Any]] = [
    {
        "name": t["function"]["name"],
        "description": t["function"]["description"],
        "parameters": t["function"]["parameters"],
    }
    for t in TOOL_SCHEMAS_OPENAI
]


class ToolRegistry:
    """Executes deterministic tools against a DataStore instance."""

    def __init__(self, store: DataStore) -> None:
        self.store = store
        self._dispatch = {
            "search_filings": self.search_filings,
            "get_filing": self.get_filing,
            "get_excerpt": self.get_excerpt,
            "search_cves": self.search_cves,
            "get_cve": self.get_cve,
            "kev_lookup": self.kev_lookup,
            "get_cwe": self.get_cwe,
            "calculator": self.calculator,
            "date_diff": self.date_diff,
        }

    def list_tools(self) -> List[str]:
        return list(self._dispatch.keys())

    def call(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if name not in self._dispatch:
            return {"error": f"Unknown tool: {name}", "available_tools": self.list_tools()}
        args = arguments or {}
        try:
            return self._dispatch[name](**args)
        except TypeError as exc:
            return {"error": f"Invalid arguments for {name}: {exc}"}
        except Exception as exc:
            return {"error": f"Tool execution error in {name}: {exc}"}

    def search_filings(
        self,
        company: Optional[str] = None,
        cik: Optional[str] = None,
        ticker: Optional[str] = None,
        form: Optional[str] = None,
        item: Optional[str] = None,
        event_category: Optional[str] = None,
        sector: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 25,
    ) -> Dict[str, Any]:
        limit = max(1, min(int(limit or 25), 100))

        # Pick narrowest indexed starting pool
        if cik:
            norm_cik = str(cik).strip().zfill(10)
            pool = self.store.sec_by_cik.get(norm_cik, [])
        elif ticker:
            pool = self.store.sec_by_ticker.get(str(ticker).strip().upper(), [])
        elif item:
            pool = self.store.sec_by_item.get(str(item).strip(), [])
        else:
            pool = self.store.sec_records

        comp_q = company.strip().lower() if company else None
        form_q = form.strip().upper() if form else None
        item_q = item.strip() if item else None
        ev_q = event_category.strip().lower() if event_category else None
        sec_q = sector.strip().lower() if sector else None

        matches = []
        for r in pool:
            if comp_q and comp_q not in r["company_name_lower"]:
                continue
            if form_q and (r["form_group"].upper() != form_q and r["form_type"].upper() != form_q):
                continue
            if item_q and item_q not in r["item_list"]:
                continue
            if ev_q and r["event_category"].lower() != ev_q:
                continue
            if sec_q and r["sec_office_sector"].lower() != sec_q:
                continue
            if date_from and r["filing_date"] < date_from:
                continue
            if date_to and r["filing_date"] > date_to:
                continue
            matches.append(r)

        results = [
            {
                "accession_number": r["accession_number"],
                "cik": r["cik"],
                "company_name": r["company_name"],
                "tickers": r["tickers"],
                "form_type": r["form_type"],
                "form_group": r["form_group"],
                "filing_date": r["filing_date"],
                "items": r["items"],
                "event_category": r["event_category"],
                "sec_office_sector": r["sec_office_sector"],
            }
            for r in matches[:limit]
        ]
        return {
            "total_matches": len(matches),
            "returned": len(results),
            "results": results,
        }

    def get_filing(self, accession_number: str) -> Dict[str, Any]:
        acc = str(accession_number).strip()
        r = self.store.sec_by_acc.get(acc)
        if not r:
            return {"error": f"Filing not found: {acc}"}
        return {
            "accession_number": r["accession_number"],
            "cik": r["cik"],
            "company_name": r["company_name"],
            "tickers": r["tickers"],
            "form_type": r["form_type"],
            "form_group": r["form_group"],
            "is_amendment": r.get("is_amendment", ""),
            "filing_date": r["filing_date"],
            "report_date": str(r.get("report_date") or ""),
            "sic": str(r.get("sic") or ""),
            "sec_office_sector": r["sec_office_sector"],
            "filer_size": str(r.get("filer_size") or ""),
            "items": r["items"],
            "primary_item": str(r.get("primary_item") or ""),
            "event_category": r["event_category"],
            "sentiment_label": r["sentiment_label"],
            "risk_tag": r["risk_tag"],
            "revenue": r["revenue"],
            "revenue_unit": str(r.get("revenue_unit") or ""),
            "net_income": r["net_income"],
            "assets": r["assets"],
            "liabilities": r["liabilities"],
            "stockholders_equity": r["stockholders_equity"],
            "cash_and_equivalents": r["cash_and_equivalents"],
            "profitability": r["profitability"],
        }

    def get_excerpt(
        self,
        accession_number: str,
        item: Optional[str] = None,
        max_chars: int = 800,
    ) -> Dict[str, Any]:
        acc = str(accession_number).strip()
        r = self.store.sec_by_acc.get(acc)
        if not r:
            return {"error": f"Filing not found: {acc}"}
        if item and item.strip() not in r["item_list"]:
            return {
                "accession_number": acc,
                "item_requested": item.strip(),
                "item_present": False,
                "items_in_filing": r["items"],
                "excerpt": "",
            }
        mc = max(100, min(int(max_chars or 800), 1500))
        ex = r["excerpt"][:mc]
        return {
            "accession_number": acc,
            "form_type": r["form_type"],
            "excerpt_type": str(r.get("excerpt_type") or ""),
            "items": r["items"],
            "excerpt": ex,
            "truncated": len(r["excerpt"]) > mc,
        }

    def search_cves(
        self,
        query: Optional[str] = None,
        cwe: Optional[str] = None,
        vendor: Optional[str] = None,
        product: Optional[str] = None,
        severity: Optional[str] = None,
        kev_only: bool = False,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        kev_date_from: Optional[str] = None,
        kev_date_to: Optional[str] = None,
        limit: int = 25,
    ) -> Dict[str, Any]:
        limit = max(1, min(int(limit or 25), 100))
        vendor_q = vendor.strip().lower() if vendor else None
        cwe_q = cwe.strip().upper() if cwe else None

        # Narrowest starting pool
        if kev_only or kev_date_from or kev_date_to:
            pool = self.store.cve_kev_list
            vendor_exact = False
        elif vendor_q and vendor_q in self.store.cve_by_vendor:
            pool = self.store.cve_by_vendor[vendor_q]
            vendor_exact = True
        elif cwe_q and cwe_q in self.store.cve_by_cwe:
            pool = self.store.cve_by_cwe[cwe_q]
            vendor_exact = False
        else:
            pool = self.store.cve_records
            vendor_exact = False

        q_lower = query.strip().lower() if query else None
        prod_q = product.strip().lower() if product else None
        sev_q = severity.strip().lower() if severity else None

        matches = []
        for r in pool:
            if kev_only and r["kev_exploited"] != "yes":
                continue
            if vendor_q and not vendor_exact:
                if vendor_q != r["vendor_lower"] and vendor_q not in r["vendor_lower"]:
                    continue
            if cwe_q and (r["primary_cwe"] != cwe_q and cwe_q not in r["cwe_ids"].upper()):
                continue
            if prod_q and prod_q not in r["product_lower"]:
                continue
            if sev_q and r["cvss_severity"] != sev_q:
                continue
            if date_from and r["published_date"] < date_from:
                continue
            if date_to and r["published_date"] > date_to:
                continue
            if kev_date_from and (not r["kev_date_added"] or r["kev_date_added"] < kev_date_from):
                continue
            if kev_date_to and (not r["kev_date_added"] or r["kev_date_added"] > kev_date_to):
                continue
            if q_lower and (q_lower not in r["description_lower"] and q_lower not in r["product_lower"]):
                continue
            matches.append(r)

        results = [
            {
                "cve_id": r["cve_id"],
                "published_date": r["published_date"],
                "vendor": r["vendor"],
                "product": r["product"],
                "primary_cwe": r["primary_cwe"],
                "cvss_base_score": r["cvss_base_score"],
                "cvss_severity": r["cvss_severity"],
                "kev_exploited": r["kev_exploited"],
                "kev_date_added": r["kev_date_added"],
            }
            for r in matches[:limit]
        ]
        return {
            "total_matches": len(matches),
            "returned": len(results),
            "results": results,
        }

    def get_cve(self, cve_id: str) -> Dict[str, Any]:
        cid = str(cve_id).strip().upper()
        r = self.store.cve_by_id.get(cid)
        if not r:
            return {"error": f"CVE not found: {cid}"}
        return {
            "cve_id": r["cve_id"],
            "published_date": r["published_date"],
            "last_modified_date": str(r.get("last_modified_date") or ""),
            "vendor": r["vendor"],
            "product": r["product"],
            "primary_cwe": r["primary_cwe"],
            "primary_cwe_name": r["primary_cwe_name"],
            "cwe_group": r["cwe_group"],
            "cvss_version": str(r.get("cvss_version") or ""),
            "cvss_base_score": r["cvss_base_score"],
            "cvss_severity": r["cvss_severity"],
            "attack_vector": str(r.get("attack_vector") or ""),
            "ssvc_exploitation": str(r.get("ssvc_exploitation") or ""),
            "kev_exploited": r["kev_exploited"],
            "description": r["description"][:400],
        }

    def kev_lookup(self, cve_id: str) -> Dict[str, Any]:
        cid = str(cve_id).strip().upper()
        r = self.store.cve_by_id.get(cid)
        if not r:
            return {"error": f"CVE not found: {cid}"}
        in_kev = r["kev_exploited"] == "yes"
        return {
            "cve_id": r["cve_id"],
            "in_kev": in_kev,
            "kev_date_added": r["kev_date_added"] if in_kev else "N/A",
            "kev_due_date": r["kev_due_date"] if in_kev else "N/A",
            "kev_ransomware_use": r["kev_ransomware_use"] if in_kev else "not_in_kev",
            "days_publish_to_kev": r["days_publish_to_kev"] if in_kev else None,
        }

    def get_cwe(self, cwe_id: str) -> Dict[str, Any]:
        cid = str(cwe_id).strip().upper()
        meta = self.store.cwe_meta.get(cid)
        if not meta:
            return {"error": f"CWE not found in dataset: {cid}"}
        return dict(meta)

    def calculator(self, expression: str) -> Dict[str, Any]:
        expr = str(expression).strip()
        if len(expr) > 200:
            return {"error": "Expression too long"}
        try:
            tree = ast.parse(expr, mode="eval")
            val = _eval_ast(tree)
            return {"expression": expr, "result": round(val, 6)}
        except Exception as exc:
            return {"error": f"Invalid expression '{expr}': {exc}"}

    def date_diff(self, date_a: str, date_b: str) -> Dict[str, Any]:
        try:
            da = date.fromisoformat(str(date_a).strip()[:10])
            db = date.fromisoformat(str(date_b).strip()[:10])
            delta = (db - da).days
            return {
                "date_a": da.isoformat(),
                "date_b": db.isoformat(),
                "days": delta,
                "abs_days": abs(delta),
            }
        except Exception as exc:
            return {"error": f"Invalid ISO date(s) ({date_a}, {date_b}): {exc}"}
