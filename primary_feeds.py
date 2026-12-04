"""Private, terms-gated primary-release metadata, not publisher article copy."""
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin
from zoneinfo import ZoneInfo
import re
import xml.etree.ElementTree as ET
from evidence_fetch import AccessError, SENSITIVE, _host, _valid_url, _robots, check_rights

REPORTS = {
    "wngsr": ("https://www.eia.gov/naturalgas/storage/", "Weekly Natural Gas Storage Report", "Natural Gas"),
    "wpsr": ("https://www.eia.gov/petroleum/supply/weekly/", "Weekly Petroleum Status Report", "Oil & Energy"),
    "steo": ("https://www.eia.gov/outlooks/steo/", "Short-Term Energy Outlook", "Oil & Energy"),
}
FEEDS = {
    "eia_whats_new": ("https://www.eia.gov/about/new/WNtest3.php","rss"),
    "eia_today": ("https://www.eia.gov/rss/todayinenergy.xml","rss"),
    "doe_news": ("https://www.energy.gov/rss/energygov/2193718","rss"),
    "doe_hydrocarbons": ("https://www.energy.gov/rss/hgeo/2282977","rss"),
    "federal_register_doe": ("https://www.federalregister.gov/api/v1/documents.rss","rss"),
    "weather": ("https://www.weather.gov/news","index"),
    "nhc": ("https://www.nhc.noaa.gov/index-at.xml","rss"),
    "bsee": ("https://www.bsee.gov/newsroom/news-items","index"),
    "boem": ("https://www.boem.gov/newsroom/news-items","index"),
    **{k:(v[0],"report") for k,v in REPORTS.items()},
}
FR_QUERY = "?conditions%5Bagencies%5D%5B%5D=energy-department"
PRIMARY_HOSTS = frozenset(_host(url) for url,_ in FEEDS.values())
DATE_RE = r"(?:[A-Z][a-z]{2,8}\.?\s+\d{1,2},\s+\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})"
NY = ZoneInfo("America/New_York")
MAX_ITEMS = 12
MAX_FEED_BYTES = 1_000_000

def as_date(raw):
    raw=raw.strip().replace(".", "")
    for fmt in ("%Y-%m-%d","%B %d, %Y","%b %d, %Y","%m/%d/%Y"):
        try: return datetime.strptime(raw,fmt).date()
        except ValueError: pass
    return None

def timestamp(raw):
    try:
        d=datetime.fromisoformat(raw.replace("Z","+00:00"))
    except (ValueError, AttributeError):
        try: d=parsedate_to_datetime(raw)
        except (ValueError,TypeError,IndexError,OverflowError): return None
    return d if d.utcoffset() is not None else None

def category(title, default=None):
    # Order is intentional; LNG is not generic gas, and power generation is
    # a power story unless the explicit LNG rule applies.
    t=title.lower()
    for pattern, beat in (
        (r"\blng\b|liquefied natural gas","LNG"),
        (r"sanctions|geopolitic|strait of hormuz|energy security","Geopolitics"),
        (r"electricity|electric power|power grid|generation|nuclear|solar|wind|battery|transmission","Power & Electricity"),
        (r"investment|financing|loan guarantee|lease sale|construction|infrastructure","Infrastructure & Investment"),
        (r"natural gas|gas storage|gas pipeline","Natural Gas"),
        (r"crude|petroleum|oil|gasoline|refin|offshore drilling","Oil & Energy"),
    ):
        if re.search(pattern,t): return beat
    return default

def report_kind(title):
    t=title.lower()
    if re.search(r"weekly natural gas storage report",t): return "wngsr"
    if re.search(r"weekly petroleum status report",t): return "wpsr"
    if re.search(r"short.term energy outlook|\bsteo\b",t): return "steo"
    return None

class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]; self.links=[]; self.link=None; self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"): self.skip+=1
        if tag=="a" and not self.skip:
            self.link=[dict(attrs).get("href",""),[]]
    def handle_data(self,data):
        if not self.skip:
            self.parts.append(data)
            if self.link is not None: self.link[1].append(data)
    def handle_endtag(self,tag):
        if tag in ("script","style") and self.skip: self.skip-=1
        if tag=="a" and self.link is not None:
            self.links.append((self.link[0]," ".join(" ".join(self.link[1]).split())))
            self.link=None

def report_release_date(raw, kind):
    """Require the current report heading and explicit release date, never next release."""
    p=Page(); p.feed(raw.decode("utf-8")); p.close()
    text=" ".join(" ".join(p.parts).split())
    if REPORTS[kind][1].lower() not in text.lower(): return None
    # Remove 'next release date' before matching; dates cannot be inferred
    # from the current clock, week-ending date, or historical issue list.
    text=re.sub(r"(?i)next\s+release\s+date\s*:?\s*"+DATE_RE,"",text)
    found={as_date(x) for x in re.findall(r"(?i)(?<!next )\brelease\s+date\s*:?\s*("+DATE_RE+r")",text)}
    found.discard(None)
    return next(iter(found)) if len(found)==1 else None

def report_url_kind(url):
    for kind,(fixed,_,_) in REPORTS.items():
        if url==fixed: return kind
    if _host(url)=="eia.gov" and re.fullmatch(r"/petroleum/supply/weekly/archive/\d{4}/\d{4}_\d{2}_\d{2}/wpsr_\d{4}_\d{2}_\d{2}\.php",urlsplit(url).path):
        return "wpsr"
    return None

def report_archive_links(raw,base,cutoff):
    p=Page(); p.feed(raw.decode("utf-8")); p.close()
    found={}
    for href,label in p.links:
        url=urljoin(base,href)
        if not _valid_url(url) or report_url_kind(url)!="wpsr" or url==base: continue
        d=as_date(label)
        if d and 0<(cutoff.astimezone(NY).date()-d).days<=7:
            found[url]=d
    return sorted(found.items(),key=lambda pair:(pair[1],pair[0]),reverse=True)[:2]

def rss_rows(raw):
    if re.search(br"<!\s*(?:DOCTYPE|ENTITY)",raw,re.I): raise ValueError("unsafe XML")
    root=ET.fromstring(raw)
    def local(tag): return tag.rsplit("}",1)[-1]
    for node in root.iter():
        if local(node.tag) not in ("item","entry"): continue
        fields={local(x.tag): x for x in node}
        title=fields.get("title"); link=fields.get("link")
        if title is None or link is None: continue
        url=link.get("href") or link.text or ""
        stamp=next((fields[x].text for x in ("pubDate","published","date") if x in fields),None)
        if not stamp: continue
        yield title.text or "",url.strip(),timestamp(stamp)

def index_rows(raw,base):
    # Use only links and explicit dates in the same anchor, or a date in
    # the immediately adjacent visible listing text. No crawl of arbitrary links.
    p=Page(); p.feed(raw.decode("utf-8")); p.close()
    for href,title in p.links:
        url=urljoin(base,href)
        path=urlsplit(url).path
        if _host(base) in ("bsee.gov","boem.gov"):
            if not re.match(r"/newsroom/(?:press-releases|news-items)/.+",path): continue
        elif not path.startswith("/news/"): continue
        match=re.search(DATE_RE,title)
        if not match:
            # Drupal listings render date immediately before the headline.
            flat=" ".join(" ".join(p.parts).split())
            m=re.search(r"("+DATE_RE+r")\s*(?:\|\s*(?:Press Release|News Item)\s*)?"+re.escape(title),flat)
            match=m
        d=as_date(match.group(1) if match and match.lastindex else match.group(0)) if match else None
        if d: yield title,url,datetime.combine(d,datetime.min.time(),NY)

def read_metadata(fetcher,url,query=None):
    """Reuse the evidence guard, robots, host cooldown and no-redirect transport."""
    origin=urlsplit(url)
    with fetcher.lock:
        _,raw=fetcher._request("https://"+origin.netloc+"/robots.txt",256000,robots=True)
        try: robots=raw.decode("utf-8-sig")
        except UnicodeError: raise AccessError("robots_unavailable") from None
        if re.search(r"<(?:html|!doctype)\b",robots,re.I): raise AccessError("robots_unavailable")
        actual=url+query if query else url
        allowed,delay=_robots(robots,actual)
        if not allowed: raise AccessError("robots_denied")
        host=_host(url)
        fetcher.next_at[host]=max(fetcher.next_at.get(host,0),fetcher.clock()+delay)
        _,body=fetcher._request(url,MAX_FEED_BYTES,delay,request_url=actual if query else None)
        return body

def collect_primary(fetcher,terms,as_of):
    """Return private leads and count-only per-feed results. No model or persistence."""
    cutoff=timestamp(as_of)
    if cutoff is None: raise ValueError("Invalid primary cutoff")
    leads={}; results={}
    for name,(url,mode) in FEEDS.items():
        host=_host(url); before=fetcher.request_counts.get(host,0)
        row={"status":"blocked","reason":"rights_policy_unavailable","leads":0,"requests":0}
        results[name]=row
        if not terms.get(host): continue
        try:
            raw=read_metadata(fetcher,url,FR_QUERY if name=="federal_register_doe" else None)
            if mode=="report":
                d=report_release_date(raw,name)
                candidates=[(REPORTS[name][1],url,datetime.combine(d,datetime.min.time(),NY))] if d else []
                if name=="wpsr":
                    for archive,declared in report_archive_links(raw,url,cutoff):
                        try: actual=report_release_date(read_metadata(fetcher,archive),name)
                        except (AccessError,ValueError,UnicodeError): continue
                        if actual==declared:
                            candidates.append((REPORTS[name][1],archive,datetime.combine(actual,datetime.min.time(),NY)))
                    if len(candidates)>1:
                        # Prefer immutable dated archive for a duplicate release date.
                        candidates=list({c[2].date():c for c in candidates}.values())
            elif mode=="rss": candidates=list(rss_rows(raw))
            else: candidates=list(index_rows(raw,url))
            for title,link,stamp in candidates:
                if not stamp or not title or SENSITIVE.search(title) or len(title)>400 or not _valid_url(link) or _host(link)!=host: continue
                # Date-only index/report rows are eligible only on a prior
                # Eastern calendar day; no midnight timestamp is treated as
                # verified release time.
                if stamp>cutoff or cutoff-stamp>timedelta(days=7): continue
                if mode!="rss" and stamp.date()>=cutoff.astimezone(NY).date(): continue
                try: check_rights(link,fetcher.policy_path,fetcher.approved_path)
                except AccessError: continue
                if name=="federal_register_doe" and re.search(r"\bFERC\b|Federal Energy Regulatory Commission",title,re.I): continue
                kind=report_kind(title) if host=="eia.gov" else None
                if name=="eia_whats_new" and not kind: continue
                # A dated feed may describe a rolling URL. Only the report
                # page's explicit current release date can establish report identity.
                if kind and mode!="report": continue
                beat=REPORTS[kind][2] if kind else category(title, "Oil & Energy" if name in ("bsee","boem") else None)
                if name in ("nhc","weather"):
                    if not re.search(r"hurricane|tropical storm|gulf|extreme heat|winter storm|freeze|energy|power",title,re.I): continue
                    beat="Power & Electricity"
                if not beat: continue
                if link in leads: continue
                leads[link]={"url":link,"title":title,"category":beat,"origin":"primary_release",
                    "observed_time_utc":stamp.astimezone(timezone.utc).isoformat(),
                    "publication_date":stamp.astimezone(NY).date().isoformat(),
                    "publisher_time_verified":mode=="rss","date_only":mode!="rss","report_type":kind,
                    "material":False}
                row["leads"]+=1
                if row["leads"]>=MAX_ITEMS: break
            row.update(status="worked" if row["leads"] else "no_facts",reason=None if row["leads"] else "no_facts")
        except AccessError as exc: row.update(status="access_error",reason=exc.code)
        except (ValueError,UnicodeError,ET.ParseError,TypeError): row.update(status="access_error",reason="invalid_response")
        finally: row["requests"]=fetcher.request_counts.get(host,0)-before
    return list(leads.values()),results

def trade_report_type(title):
    t=title.lower()
    # Actual US government reports only; explicitly exclude private/API
    # estimates, forecasts, expectations and retrospective commentary.
    if re.search(r"\bapi\b|american petroleum institute|forecast|expect|estimate ahead|preview|survey|could|may |last week.s report",t): return None
    actual=re.search(r"\b(?:rose|rise|rises|fell|fall|falls|increase\w*|decrease\w*|dip\w*|draw\w*|build\w*|withdraw\w*|inject\w*|unchanged|report\w*)\b",t)
    us=re.search(r"\bu\.?s\.?\b|united states|\beia\b",t)
    if us and actual and re.search(r"natural gas|working gas",t) and re.search(r"storage|inventor",t): return "wngsr"
    if us and actual and re.search(r"crude|gasoline|distillate|petroleum",t) and re.search(r"inventor|stockpile|\bstocks\b",t): return "wpsr"
    if re.search(r"\beia\b",t) and re.search(r"short.term energy outlook|\bsteo\b",t): return "steo"
    return None

def report_matches(record,other):
    kind=trade_report_type(record.get("title",""))
    if not kind or other.get("origin")!="primary_release" or other.get("report_type")!=kind: return False
    if report_url_kind(other.get("url") or "")!=kind or record.get("publisher_time_verified") is not True: return False
    stamp=timestamp(record.get("observed_time_utc",""))
    if stamp is None: return False
    return other.get("publication_date")==stamp.astimezone(NY).date().isoformat()
