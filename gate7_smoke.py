"""Fixed public-page extraction smoke checks, never a model or publication."""
from evidence_fetch import ERROR_CODES, _host, _numbers, validate_record, EvidenceError

SMOKE_PAGES = {
    "eia_report": "https://www.eia.gov/petroleum/supply/weekly/archive/2026/2026_12_02/wpsr_2026_12_02.php",
    "eia_today": "https://www.eia.gov/todayinenergy/detail.php?id=67944",
    "federal_register_notice": "https://www.federalregister.gov/documents/2025/06/02/2025-09881/lake-charles-lng-export-company-llc-application-for-an-amendment-to-extend-the-commencement-of",
}

def smoke(fetcher,terms):
    result={}
    for name,url in SMOKE_PAGES.items():
        host=_host(url)
        before=fetcher.request_counts.get(host,0)
        row={"status":"blocked","reason":"rights_policy_unavailable","facts":0,
             "units_preserved":None,"requests":0}
        result[name]=row
        if not terms.get(host): continue
        record=fetcher.fetch(url)
        try:
            validate_record(record)
            facts=record["facts"]
            if record["evidence_status"]=="available" and facts:
                row.update(status="available",reason=None,facts=len(facts),
                    units_preserved=all(f["numbers"]==_numbers(f["text"]) and
                                        any(n["unit"] for n in f["numbers"]) for f in facts))
            else:
                code=(record.get("access_error") or {}).get("code")
                row.update(status=record["evidence_status"],
                           reason=code if code in ERROR_CODES else "unknown_error")
        except (ValueError,TypeError,KeyError,EvidenceError):
            row.update(status="access_error",reason="invalid_response")
        finally:
            row["requests"]=fetcher.request_counts.get(host,0)-before
    return result
