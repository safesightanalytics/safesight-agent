"""In-memory indexed datastore over local SEC EDGAR and NVD/CISA CVE parquet releases."""
from __future__ import annotations

import os
from collections import defaultdict
from typing import Any, Dict, List, Optional
import pandas as pd

_PKG_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SEC_PATH = os.environ.get(
    "SAFESIGHT_SEC_PATH",
    os.path.join(_PKG_ROOT, "data", "snapshot", "sec_filings_bench.parquet"),
)
DEFAULT_CVE_PATH = os.environ.get(
    "SAFESIGHT_CVE_PATH",
    os.path.join(_PKG_ROOT, "data", "snapshot", "cve_vulnerabilities_bench.parquet"),
)


def _clean_val(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, float) and pd.isna(v):
        return None
    return v


def _safe_float(v: Any) -> Optional[float]:
    v = _clean_val(v)
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _safe_int(v: Any) -> Optional[int]:
    f = _safe_float(v)
    return int(round(f)) if f is not None else None


class DataStore:
    """Loads SEC 10-K/8-K and NVD/CISA CVE datasets into fast deterministic indexes."""

    def __init__(
        self,
        sec_path: Optional[str] = DEFAULT_SEC_PATH,
        cve_path: Optional[str] = DEFAULT_CVE_PATH,
        sec_df: Optional[pd.DataFrame] = None,
        cve_df: Optional[pd.DataFrame] = None,
    ) -> None:
        self.sec_path = sec_path or ""
        self.cve_path = cve_path or ""
        self.sec_df = sec_df if sec_df is not None else pd.read_parquet(self.sec_path)
        self.cve_df = cve_df if cve_df is not None else pd.read_parquet(self.cve_path)
        self._build_sec_indexes()
        self._build_cve_indexes()

    @classmethod
    def from_records(
        cls,
        sec_records: List[Dict[str, Any]],
        cve_records: List[Dict[str, Any]],
    ) -> "DataStore":
        """Build an in-memory DataStore from Python lists of dicts (useful for tests)."""
        return cls(
            sec_path="",
            cve_path="",
            sec_df=pd.DataFrame(sec_records),
            cve_df=pd.DataFrame(cve_records),
        )

    def _build_sec_indexes(self) -> None:
        self.sec_by_acc: Dict[str, Dict[str, Any]] = {}
        self.sec_by_cik: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.sec_by_ticker: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.sec_by_item: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.sec_records: List[Dict[str, Any]] = []

        # Convert to list of dicts once for fast iteration
        cols = [
            "accession_number", "cik", "company_name", "tickers", "exchanges",
            "form_type", "form_group", "is_amendment", "filing_date", "report_date",
            "sic", "sic_description", "sec_office_sector", "filer_size",
            "items", "item_count", "primary_item", "event_category",
            "excerpt_type", "excerpt", "sentiment_label", "risk_tag",
            "revenue", "revenue_unit", "net_income", "assets", "liabilities",
            "stockholders_equity", "cash_and_equivalents", "profitability",
            "filing_url",
        ]
        avail = [c for c in cols if c in self.sec_df.columns]
        for rec in self.sec_df[avail].to_dict("records"):
            acc = str(rec.get("accession_number") or "")
            cik = str(rec.get("cik") or "").zfill(10)
            rec["cik"] = cik
            rec["accession_number"] = acc
            rec["company_name"] = str(rec.get("company_name") or "")
            rec["company_name_lower"] = rec["company_name"].lower()
            rec["tickers"] = str(rec.get("tickers") or "")
            rec["form_type"] = str(rec.get("form_type") or "")
            rec["form_group"] = str(rec.get("form_group") or "")
            rec["filing_date"] = str(rec.get("filing_date") or "")
            rec["items"] = str(rec.get("items") or "")
            rec["event_category"] = str(rec.get("event_category") or "")
            rec["sec_office_sector"] = str(rec.get("sec_office_sector") or "")
            rec["sentiment_label"] = str(rec.get("sentiment_label") or "")
            rec["risk_tag"] = str(rec.get("risk_tag") or "")
            rec["profitability"] = str(rec.get("profitability") or "")
            rec["revenue"] = _safe_float(rec.get("revenue"))
            rec["net_income"] = _safe_float(rec.get("net_income"))
            rec["assets"] = _safe_float(rec.get("assets"))
            rec["liabilities"] = _safe_float(rec.get("liabilities"))
            rec["stockholders_equity"] = _safe_float(rec.get("stockholders_equity"))
            rec["cash_and_equivalents"] = _safe_float(rec.get("cash_and_equivalents"))
            # Privacy safeguard: never expose Item 5.07 shareholder vote excerpts (may contain director names)
            item_tokens = [x.strip() for x in rec["items"].split(";") if x.strip()]
            rec["item_list"] = item_tokens
            if "5.07" in item_tokens:
                rec["excerpt"] = "[Item 5.07 shareholder vote excerpt omitted for privacy]"
            else:
                rec["excerpt"] = str(rec.get("excerpt") or "")

            self.sec_by_acc[acc] = rec
            self.sec_by_cik[cik].append(rec)
            self.sec_records.append(rec)
            for tk in [t.strip().upper() for t in rec["tickers"].split(";") if t.strip()]:
                self.sec_by_ticker[tk].append(rec)
            for it in item_tokens:
                self.sec_by_item[it].append(rec)

        # Deterministic sort (newest first, then accession_number)
        self.sec_records.sort(key=lambda r: (r["filing_date"], r["accession_number"]), reverse=True)
        for cik_list in self.sec_by_cik.values():
            cik_list.sort(key=lambda r: (r["filing_date"], r["accession_number"]), reverse=True)
        for tk_list in self.sec_by_ticker.values():
            tk_list.sort(key=lambda r: (r["filing_date"], r["accession_number"]), reverse=True)
        for it_list in self.sec_by_item.values():
            it_list.sort(key=lambda r: (r["filing_date"], r["accession_number"]), reverse=True)

    def _build_cve_indexes(self) -> None:
        self.cve_by_id: Dict[str, Dict[str, Any]] = {}
        self.cve_by_vendor: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.cve_by_cwe: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.cve_kev_list: List[Dict[str, Any]] = []
        self.cwe_meta: Dict[str, Dict[str, Any]] = {}
        self.cve_records: List[Dict[str, Any]] = []

        cols = [
            "cve_id", "published_date", "last_modified_date", "vuln_status",
            "assigning_cna", "description", "vendor", "product", "vendors", "products",
            "cwe_ids", "primary_cwe", "primary_cwe_name", "cwe_group",
            "cvss_version", "cvss_base_score", "cvss_severity", "cvss_vector",
            "attack_vector", "attack_complexity", "privileges_required",
            "user_interaction", "ssvc_exploitation", "ssvc_automatable",
            "kev_exploited", "kev_date_added", "kev_due_date",
            "kev_ransomware_use", "days_publish_to_kev",
            "has_patch_reference", "has_vendor_advisory", "has_exploit_reference",
            "nvd_url",
        ]
        avail = [c for c in cols if c in self.cve_df.columns]
        cwe_counts: Dict[str, Dict[str, Any]] = {}

        for rec in self.cve_df[avail].to_dict("records"):
            cid = str(rec.get("cve_id") or "").upper()
            rec["cve_id"] = cid
            rec["published_date"] = str(rec.get("published_date") or "")
            rec["vendor"] = str(rec.get("vendor") or "")
            rec["vendor_lower"] = rec["vendor"].lower()
            rec["product"] = str(rec.get("product") or "")
            rec["product_lower"] = rec["product"].lower()
            rec["description"] = str(rec.get("description") or "")
            rec["description_lower"] = rec["description"].lower()
            rec["primary_cwe"] = str(rec.get("primary_cwe") or "").upper()
            rec["primary_cwe_name"] = str(rec.get("primary_cwe_name") or "")
            rec["cwe_group"] = str(rec.get("cwe_group") or "")
            rec["cwe_ids"] = str(rec.get("cwe_ids") or "")
            rec["cvss_base_score"] = _safe_float(rec.get("cvss_base_score"))
            rec["cvss_severity"] = str(rec.get("cvss_severity") or "").lower()
            rec["kev_exploited"] = str(rec.get("kev_exploited") or "no").lower()
            rec["kev_date_added"] = str(rec.get("kev_date_added") or "")
            rec["kev_due_date"] = str(rec.get("kev_due_date") or "")
            rec["kev_ransomware_use"] = str(rec.get("kev_ransomware_use") or "not_in_kev")
            rec["days_publish_to_kev"] = _safe_int(rec.get("days_publish_to_kev"))

            self.cve_by_id[cid] = rec
            self.cve_records.append(rec)
            if rec["vendor_lower"]:
                self.cve_by_vendor[rec["vendor_lower"]].append(rec)
            if rec["kev_exploited"] == "yes":
                self.cve_kev_list.append(rec)

            pcwe = rec["primary_cwe"]
            if pcwe:
                self.cve_by_cwe[pcwe].append(rec)
                if pcwe not in cwe_counts:
                    cwe_counts[pcwe] = {
                        "cwe_id": pcwe,
                        "cwe_name": rec["primary_cwe_name"],
                        "cwe_group": rec["cwe_group"],
                        "total_cves": 0,
                        "kev_cves": 0,
                        "severity_counts": defaultdict(int),
                    }
                cwe_counts[pcwe]["total_cves"] += 1
                if rec["kev_exploited"] == "yes":
                    cwe_counts[pcwe]["kev_cves"] += 1
                cwe_counts[pcwe]["severity_counts"][rec["cvss_severity"]] += 1

        self.cve_records.sort(key=lambda r: (r["published_date"], r["cve_id"]), reverse=True)
        self.cve_kev_list.sort(key=lambda r: (r["kev_date_added"], r["cve_id"]), reverse=True)
        for vlist in self.cve_by_vendor.values():
            vlist.sort(key=lambda r: (r["published_date"], r["cve_id"]), reverse=True)
        for clist in self.cve_by_cwe.values():
            clist.sort(key=lambda r: (r["published_date"], r["cve_id"]), reverse=True)
        for cid, meta in cwe_counts.items():
            meta["severity_counts"] = dict(meta["severity_counts"])
            self.cwe_meta[cid] = meta
