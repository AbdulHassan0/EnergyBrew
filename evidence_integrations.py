"""Bounded, read-only endpoint probes. Feed rows are not story evidence."""
import json
import os
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlsplit
from evidence_fetch import AccessError, _robots, _host, approved_publishers, check_rights

ERCOT="https://api.ercot.com/api/public-reports/np3-233-cd/hourly_res_outage_cap"
SEC="https://www.sec.gov/cgi-bin/browse-edgar"
OFAC="https://ofac.treasury.gov/recent-actions"
ENDPOINTS={"ercot":ERCOT,"agsi":"https://agsi.gie.eu/api","alsi":"https://alsi.gie.eu/api","edgar":SEC,"ofac":OFAC}

class RecentActions(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=set()
    def handle_starttag(self,tag,attrs):
        href=dict(attrs).get("href") or ""
        if tag=="a" and re.fullmatch(r"/recent-actions/\d{8}(?:_\d+)?",href):
            self.links.add(href)

def count_rows(name,raw):
    if name=="edgar":
        if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
            raise ValueError("unsafe XML")
        root=ET.fromstring(raw)
        if root.tag!="{http://www.w3.org/2005/Atom}feed":
            raise ValueError("unexpected feed")
        return len(root.findall("{http://www.w3.org/2005/Atom}entry"))
    if name=="ofac":
        p=RecentActions(); p.feed(raw.decode("utf-8")); return len(p.links)
    payload=json.loads(raw)
    rows=payload.get("data")
    if not isinstance(rows,list):
        raise ValueError("unexpected API schema")
    return len(rows)

def probe(name,fetcher,env=None):
    env=os.environ if env is None else env
    url=ENDPOINTS[name]; host=_host(url)
    before=fetcher.request_counts.get(host,0)
    result={"status":"omission","reason":None,"rows":0,"requests":0}
    headers={"Accept":"application/json"}
    api=name in ("ercot","agsi","alsi")
    try:
        if name=="ercot":
            key=env.get("ERCOT_SUBSCRIPTION_KEY"); token=env.get("ERCOT_ID_TOKEN")
            if not key or not token:
                result["status"]="unavailable"; result["reason"]="missing_credentials"; return result
            headers.update({"Ocp-Apim-Subscription-Key":key,"Authorization":"Bearer "+token})
        elif name in ("agsi","alsi"):
            key=env.get("GIE_API_KEY")
            if not key:
                result["status"]="unavailable"; result["reason"]="missing_credentials"; return result
            headers["x-key"]=key
        elif name=="edgar":
            ua=env.get("EVIDENCE_CONTACT_UA","")
            if not re.search(r"[^\s@]+@[^\s@]+\.[^\s@]+",ua) or "\n" in ua or "\r" in ua:
                result["status"]="unavailable"; result["reason"]="missing_contact"; return result
            headers={"Accept":"application/atom+xml","User-Agent":ua}
        else:
            headers={"Accept":"text/html"}
        if any("\n" in v or "\r" in v for v in headers.values()):
            result["reason"]="invalid_credentials"; return result
        if host not in approved_publishers(fetcher.approved_path):
            result["reason"]="unapproved_host"; return result
        check_rights(url,fetcher.policy_path,fetcher.approved_path,api=api)
        request_url=url+"?action=getcurrent&type=8-K&count=100&output=atom" if name=="edgar" else url
        origin=urlsplit(url)
        with fetcher.lock:
            # Never attach authentication headers to robots requests.
            _,raw=fetcher._request("https://"+origin.netloc+"/robots.txt",256000,robots=True,api=api)
            robots=raw.decode("utf-8-sig")
            if re.search(r"<(?:html|!doctype)\b",robots,re.I):
                raise AccessError("robots_unavailable")
            allowed,delay=_robots(robots,request_url)
            if not allowed: raise AccessError("robots_denied")
            fetcher.next_at[host]=max(fetcher.next_at.get(host,0),fetcher.clock()+delay)
            _,raw=fetcher._request(url,1000000,delay,api=api,
                                   request_url=request_url if name=="edgar" else None,
                                   extra_headers=headers)
        result["rows"]=count_rows(name,raw)
        result["status"]="worked" if result["rows"] else "no_facts"
        return result
    except AccessError as exc:
        result["status"]="robots_denied" if exc.code=="robots_denied" else "access_error"
        result["reason"]=exc.code
        return result
    except (ValueError,TypeError,UnicodeError,ET.ParseError,AttributeError):
        result["status"]="access_error"; result["reason"]="invalid_response"; return result
    finally:
        result["requests"]=fetcher.request_counts.get(host,0)-before
