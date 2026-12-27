from safesight_agent.backends import MockBackend
from safesight_agent.envs.research.datastore import DataStore
from safesight_agent.runner import run_research_task


def _mini_store() -> DataStore:
    sec_rows = [
        {
            "accession_number": "0000000001-26-000001",
            "cik": "0000000001",
            "company_name": "Acme Corp",
            "tickers": "ACME",
            "form_type": "10-K",
            "form_group": "10-K",
            "filing_date": "2026-02-15",
            "items": "",
            "event_category": "annual_report",
            "sec_office_sector": "Technology",
            "sentiment_label": "positive",
            "risk_tag": "moderate",
            "revenue": 1000000.0,
            "net_income": 250000.0,
            "profitability": "profitable",
            "excerpt": "Annual filing summary.",
        }
    ]
    cve_rows = [
        {
            "cve_id": "CVE-2026-99999",
            "published_date": "2026-01-10",
            "vendor": "acme",
            "product": "widget",
            "description": "Buffer overflow in widget parser.",
            "primary_cwe": "CWE-120",
            "primary_cwe_name": "Buffer Copy without Checking Size of Input",
            "cwe_group": "memory_safety",
            "cvss_base_score": 9.8,
            "cvss_severity": "critical",
            "kev_exploited": "yes",
            "kev_date_added": "2026-01-15",
            "kev_due_date": "2026-02-05",
            "kev_ransomware_use": "known",
            "days_publish_to_kev": 5,
        }
    ]
    return DataStore.from_records(sec_rows, cve_rows)


def test_research_runner_with_mock_backend():
    store = _mini_store()
    task = {
        "task_id": "unit_cve_001",
        "task_family": "cve_kev_response_window",
        "domain": "cve",
        "difficulty": "easy",
        "prompt": "Find the KEV remediation window for CVE-2026-99999.",
        "params": {"cve_id": "CVE-2026-99999"},
        "gold_answer": {
            "vendor": "acme",
            "kev_date_added": "2026-01-15",
            "kev_due_date": "2026-02-05",
            "remediation_window_days": 21,
            "kev_ransomware_use": "known",
        },
        "grading_spec": {
            "type": "structured_dict",
            "fields": {
                "vendor": {"type": "exact"},
                "kev_date_added": {"type": "exact"},
                "kev_due_date": {"type": "exact"},
                "remediation_window_days": {"type": "numeric", "abs_tol": 0},
                "kev_ransomware_use": {"type": "exact"},
            },
        },
    }

    rec = run_research_task(backend=MockBackend(), store=store, task=task, max_steps=10)
    assert rec.status == "submitted"
    assert rec.score.passed is True
    assert rec.score.score == 1.0
    assert len(rec.steps) == 4  # get_cve, kev_lookup, date_diff, final_answer
