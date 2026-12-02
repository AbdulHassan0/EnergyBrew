"""Gate 2: conservative, deterministic evidence extraction; no model or publishing.

Catalogued US federal primary-source hosts and explicitly user-approved hosts are eligible for article reads.
Commercial RSS availability is not article extraction permission. All HTTP
bodies are transient in memory; only bounded fact spans and provenance may be
written to the private store. A supplied alternative is a separate source, not
a retry, mirror or proof that the original was read.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import source_catalog

ROOT = Path(__file__).resolve().parent
AGENT = "EnergyBrewEvidence"
MAX_BYTES = 1_000_000
MAX_FACTS = 4
FEDERAL_HOSTS = {"eia.gov", "energy.gov", "nrc.gov", "federalregister.gov"}
EXPLICIT_BLOCKS = {"rigzone.com", "ogj.com", "oilgasjournal.com",
                   "lngprime.com", "energy-storage.news", "powermag.com",
                   "power-eng.com", "lngindustry.com"}
SENSITIVE = re.compile(
    r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|"
    r"\b(?:api[_ -]?key|access[_ -]?token|password|authorization|client[_ -]?secret)"
    r"\s*[:=]\s*\S+|\bBearer\s+[A-Za-z0-9._-]+|\b(?:sk-[A-Za-z0-9_-]{12,}|"
    r"gh[pousr]_[A-Za-z0-9]{12,}|AKIA[A-Z0-9]{16})", re.I)
NUMBER = re.compile(
    r"(?<![\w.])(?P<value>[$€£]?[+-]?\d[\d,]*(?:\.\d+)?)"
    r"(?P<gap>[ \t]*)(?P<unit>million metric tons|million tonnes|million barrels per day|"
    r"billion cubic feet per day|million cubic feet per day|"
    r"MMBtu/d|MMBtu|MMcf/d|Bcf/d|MMcf|Bcf|Mcf/d|Mcf|Tcf|"
    r"MMbbl/d|kbbl/d|bbl/d|bpd|kbpd|mbpd|mtpa|MTPA|"
    r"GWh|MWh|kWh|TWh|GW|MW|kW|"
    r"million|billion|trillion|barrels|tonnes|tons|percent|%|"
    r"USD|EUR|dollars|cents|psi|psig|miles|km|days|years|hours)?(?!\w|\.\d)", re.I)
PAYWALL = re.compile(
    r"subscribe to (?:continue|read|access)|(?:sign|log) in to (?:continue|read|access)|"
    r"subscription required|premium subscribers only|this article is for subscribers|"
    r"members only|unlock (?:this|the) article|paywall", re.I)
RECORD_KEYS = {"original_url", "reviewed_source_url", "source_kind", "publisher",
               "publication_date", "publication_date_verified", "publication_date_basis",
               "fetched_at_utc", "facts", "access_error", "evidence_status"}
ERROR_CODES = {"invalid_url", "rights_blocked", "rights_policy_unavailable",
               "alternative_not_independent", "robots_denied", "robots_unavailable",
               "http_401", "http_403", "http_429", "http_error", "redirect",
               "timeout", "network_error", "response_too_large", "unsupported_content",
               "paywall", "cooldown", "no_facts"}


class EvidenceError(ValueError):
    """Invalid evidence or unsafe persistence location."""


class AccessError(Exception):
    def __init__(self, code, status=None):
        self.code, self.status = code, status
        super().__init__(code)


def _host(url):
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def _valid_url(url):
    if not isinstance(url, str) or len(url) > 2048 or SENSITIVE.search(url):
        return False
    try:
        p = urlsplit(url)
        if (p.scheme != "https" or not p.hostname or p.username or p.password
                or p.port not in (None, 443) or p.fragment
                or any(c.isspace() or ord(c) < 32 for c in url)):
            return False
        # Do not persist arbitrary query strings, tokens or tracking identifiers.
        return all(k in {"id", "document_number"} and
                   re.fullmatch(r"[A-Za-z0-9_-]{1,80}", v)
                   for k, v in parse_qsl(p.query, keep_blank_values=True, strict_parsing=True))
    except (ValueError, UnicodeError):
        return False


def _matches(host, domains):
    return any(host == d or host.endswith("." + d) for d in domains)


def approved_publishers(path=None):
    """Read exact-host user grants; malformed configuration fails closed."""
    path = Path(path or ROOT / "editorial" / "evidence_sources.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("schema_version") != 1 or not isinstance(data.get("publishers"), list):
            raise ValueError("Invalid publisher registry")
        result = {}
        for entry in data["publishers"]:
            if not isinstance(entry, dict) or set(entry) != {
                    "host", "publisher", "permission_reference", "approved_by_user"}:
                raise ValueError("Invalid grant schema")
            host = entry["host"]
            publisher = entry["publisher"]
            if (not isinstance(host, str) or not re.fullmatch(
                    r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}", host)
                    or host.startswith("www.") or ".." in host or host in result
                    or not isinstance(publisher, str) or not 1 <= len(publisher) <= 120
                    or SENSITIVE.search(publisher) or entry["approved_by_user"] is not True
                    or not _valid_url(entry["permission_reference"])):
                raise ValueError("Invalid publisher grant")
            result[host] = publisher
        return result
    except (OSError, ValueError, TypeError, AttributeError):
        raise AccessError("rights_policy_unavailable") from None


def check_rights(url, policy_path=None, approved_path=None):
    """Return catalog publisher or raise; inspect both rights inventories each time."""
    if not _valid_url(url):
        raise AccessError("invalid_url")
    host = _host(url)
    try:
        policy = Path(policy_path or ROOT / "SOURCE_RIGHTS.md").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise AccessError("rights_policy_unavailable") from None
    if ("Explicit restrictions and safe defaults" not in policy
            or "Rigzone / Oil & Gas Journal" not in policy
            or "metadata" not in policy.lower()):
        raise AccessError("rights_policy_unavailable")
    blocked = set(EXPLICIT_BLOCKS)
    for registry in (source_catalog.PARKED_SOURCES, source_catalog.SOURCE_CANDIDATES):
        blocked.update(_host(item["url"]) for item in registry.values())
    for line in policy.splitlines():
        if line.startswith("|") and re.search(r"\b(?:BLOCK|pending|Disabled)\b", line, re.I):
            blocked.update(_host(u.rstrip(".,;)")) for u in re.findall(r"https?://[^\s|]+", line))
    if _matches(host, blocked):
        raise AccessError("rights_blocked")
    # Federal primary sources: only factual information, no redistribution of
    # third-party works or general commercial HTML extraction.
    for publisher, endpoint in (*source_catalog.DAILY_SOURCES, *source_catalog.REFERENCE_SOURCES):
        if host == _host(endpoint) and host in FEDERAL_HOSTS:
            return publisher
    grants = approved_publishers(approved_path)
    if host in grants:
        return grants[host]
    raise AccessError("rights_blocked")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _transport(url, timeout, limit):
    """One HTTP request; no redirects, retries, cookies or credentials."""
    request = Request(url, headers={"User-Agent": AGENT + "/1.0",
                                    "Accept": "text/html,text/plain"})
    start = time.monotonic()
    try:
        with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            chunks, length = [], 0
            while True:
                if time.monotonic() - start > timeout:
                    raise AccessError("timeout")
                chunk = response.read(min(16384, limit + 1 - length))
                if not chunk:
                    break
                chunks.append(chunk)
                length += len(chunk)
                if length > limit:
                    raise AccessError("response_too_large")
            return response.status, dict(response.headers.items()), b"".join(chunks)
    except HTTPError as exc:
        status = exc.code
        headers = dict(exc.headers.items()) if exc.headers else {}
        exc.close()
        return status, headers, b""
    except (TimeoutError,):
        raise AccessError("timeout") from None
    except URLError as exc:
        raise AccessError("timeout" if isinstance(exc.reason, TimeoutError)
                          else "network_error") from None
    except OSError:
        raise AccessError("network_error") from None


def _header(headers, name):
    return next((str(v) for k, v in headers.items() if k.lower() == name.lower()), "")


def _robots(body, url):
    """Conservative robots parser with wildcard/end anchors and longest match."""
    groups, agents, rules = [], [], []
    for line in body.splitlines():
        key, sep, value = line.split("#", 1)[0].partition(":")
        if not sep:
            continue
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if rules:
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(value.lower())
        elif agents and key in {"allow", "disallow", "crawl-delay", "request-rate"}:
            rules.append((key, value))
    if agents:
        groups.append((agents, rules))
    specific = [len(a) for aa, _ in groups for a in aa
                if a != "*" and a and a in AGENT.lower()]
    best = max(specific, default=0)
    applicable = [rr for aa, rr in groups if any(
        (a == "*" and best == 0) or (a != "*" and len(a) == best and a in AGENT.lower())
        for a in aa)]
    p = urlsplit(url)
    target = p.path or "/"
    if p.query:
        target += "?" + p.query
    matches, delay = [], 0.0
    for rr in applicable:
        for key, value in rr:
            if key in {"crawl-delay", "request-rate"}:
                try:
                    if key == "crawl-delay":
                        d = float(value)
                    else:
                        count, seconds = value.split("/")
                        d = float(seconds) / float(count)
                    if not 0 <= d < float("inf"):
                        raise ValueError()
                    delay = max(delay, d)
                except (ValueError, ZeroDivisionError):
                    raise AccessError("robots_unavailable") from None
            elif value:
                end = value.endswith("$")
                pattern = value[:-1] if end else value
                regex = "^" + re.escape(pattern).replace(r"\*", ".*") + ("$" if end else "")
                if re.search(regex, target):
                    matches.append((len(pattern.replace("*", "")), key == "allow"))
    return (max(matches)[1] if matches else True), delay


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paragraphs, self.meta, self.stack = [], {}, []
        self.current = None
        self.paywall = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            key = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            self.meta[key] = a.get("content") or ""
        if tag == "time" and (a.get("itemprop") or "").lower() == "datepublished":
            self.meta.setdefault("datepublished", a.get("datetime") or "")
        if any(PAYWALL.search(str(a.get(k) or "")) for k in ("id", "class")):
            self.paywall = True
        if tag not in {"meta", "link", "img", "br", "hr", "input", "source", "area", "wbr"}:
            self.stack.append(tag)
        if tag == "p" and not set(self.stack) & {"nav", "footer", "header", "aside", "script", "style"}:
            self.current = []

    def handle_endtag(self, tag):
        if tag == "p" and self.current is not None:
            self.paragraphs.append(" ".join("".join(self.current).split()))
            self.current = None
        if tag in self.stack:
            del self.stack[len(self.stack) - 1 - self.stack[::-1].index(tag):]

    def handle_data(self, data):
        if not set(self.stack) & {"script", "style"}:
            if PAYWALL.search(data):
                self.paywall = True
            if self.current is not None:
                self.current.append(data)


def _numbers(text):
    return [{"value": m["value"], "unit": m["unit"] or ""} for m in NUMBER.finditer(text)]


def _extract(page, url):
    # Preserve only short numeric evidence spans, never a complete page or
    # paragraph collection. No guessing units for bare numbers.
    facts, seen = [], set()
    total_chars = sum(len(p) for p in page.paragraphs)
    budget = min(600, total_chars // 2)
    for paragraph in page.paragraphs:
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", paragraph):
            sentence = sentence.strip()
            numbers = _numbers(sentence)
            if (not 20 <= len(sentence) <= 200 or not any(n["unit"] for n in numbers)
                    or SENSITIVE.search(sentence) or sentence in seen
                    or len(sentence) > budget):
                continue
            fid = hashlib.sha256((url + "\n" + sentence).encode()).hexdigest()[:24]
            facts.append({"id": fid, "text": sentence, "numbers": numbers})
            seen.add(sentence)
            budget -= len(sentence)
            if len(facts) == MAX_FACTS:
                return facts
    return facts


def _publication(page):
    for key in ("article:published_time", "datepublished", "publication_date", "pubdate"):
        raw = page.meta.get(key, "")
        try:
            if len(raw) == 10:
                value = date.fromisoformat(raw)
            else:
                value = datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
            if value <= datetime.now(timezone.utc).date():
                return value.isoformat(), True, "publisher_metadata"
        except (ValueError, TypeError):
            continue
    return None, False, "not_verified"


class EvidenceFetcher:
    def __init__(self, *, timeout=10, cooldown=2, transport=None, policy_path=None, approved_path=None,
                 clock=time.monotonic, sleeper=time.sleep):
        if not 0 < timeout <= 30 or not 0 < cooldown <= 30:
            raise ValueError("timeout and cooldown must be positive and bounded")
        self.timeout, self.cooldown = timeout, cooldown
        self.transport, self.policy_path = transport or _transport, policy_path
        self.approved_path = approved_path
        self.clock, self.sleeper = clock, sleeper
        self.next_at, self.denied = {}, {}
        self.lock = threading.RLock()

    def _request(self, url, limit, delay=0, robots=False):
        check_rights(url, self.policy_path, self.approved_path)
        host = _host(url)
        if host in self.denied:
            raise AccessError("cooldown")
        wait = self.next_at.get(host, 0) - self.clock()
        if wait > self.timeout:
            raise AccessError("cooldown")
        if wait > 0:
            self.sleeper(wait)
        try:
            status, headers, body = self.transport(url, self.timeout, limit)
        finally:
            self.next_at[host] = self.clock() + max(self.cooldown, delay)
        if status in (401, 403, 429):
            # No further calls to this host during this fetcher lifetime.
            self.denied[host] = status
            raise AccessError("http_" + str(status), status)
        if 300 <= status < 400:
            self.denied[host] = status
            raise AccessError("redirect", status)
        if robots and status == 404:
            return headers, b""
        if status != 200:
            raise AccessError("robots_unavailable" if robots else "http_error", status)
        if len(body) > limit:
            raise AccessError("response_too_large")
        return headers, body

    def fetch(self, original_url, *, alternative_url=None):
        valid_original = _valid_url(original_url)
        chosen = alternative_url if alternative_url is not None else original_url
        record = {"original_url": original_url if valid_original else None,
                  "reviewed_source_url": None, "source_kind": "alternative" if alternative_url is not None else "original",
                  "publisher": None, "publication_date": None, "publication_date_verified": False,
                  "publication_date_basis": "not_verified", "fetched_at_utc": None,
                  "facts": [], "access_error": None, "evidence_status": "access_error"}
        try:
            if not valid_original or not _valid_url(chosen):
                raise AccessError("invalid_url")
            if alternative_url is not None and (_matches(_host(chosen), {_host(original_url)})
                    or _matches(_host(original_url), {_host(chosen)})):
                raise AccessError("alternative_not_independent")
            record["publisher"] = check_rights(chosen, self.policy_path, self.approved_path)
            with self.lock:
                origin = urlsplit(chosen)
                robots_url = "https://" + origin.netloc + "/robots.txt"
                _, raw = self._request(robots_url, 256_000, robots=True)
                try:
                    robots_text = raw.decode("utf-8-sig")
                except UnicodeError:
                    raise AccessError("robots_unavailable") from None
                if re.search(r"<(?:html|!doctype)\b", robots_text, re.I):
                    raise AccessError("robots_unavailable")
                allowed, delay = _robots(robots_text, chosen)
                if not allowed:
                    raise AccessError("robots_denied")
                host = _host(chosen)
                self.next_at[host] = max(self.next_at.get(host, 0), self.clock() + delay)
                headers, raw = self._request(chosen, MAX_BYTES, delay)
                record["fetched_at_utc"] = datetime.now(timezone.utc).isoformat()
                if "text/html" not in _header(headers, "Content-Type").lower():
                    raise AccessError("unsupported_content")
                page = _Page()
                page.feed(raw.decode("utf-8", errors="replace"))
                page.close()
                if (page.paywall or re.search(r'"isAccessibleForFree"\s*:\s*(?:false|"false")', raw.decode("utf-8", errors="replace"), re.I)):
                    self.denied[host] = "paywall"
                    raise AccessError("paywall")
                record["reviewed_source_url"] = chosen
                (record["publication_date"], record["publication_date_verified"],
                 record["publication_date_basis"]) = _publication(page)
                record["facts"] = _extract(page, chosen)
                if not record["facts"]:
                    record["evidence_status"] = "no_facts"
                    raise AccessError("no_facts")
                record["evidence_status"] = "available"
        except AccessError as exc:
            record["access_error"] = {"code": exc.code, "http_status": exc.status}
        except TimeoutError:
            record["access_error"] = {"code": "timeout", "http_status": None}
        return record


def _git(root, *args):
    try:
        return subprocess.run(["git", "-C", str(root), *args], check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=10).stdout.decode("utf-8", errors="surrogateescape")
    except (OSError, subprocess.SubprocessError) as exc:
        raise EvidenceError("Cannot establish private git path safety") from exc


def private_path(path=None, *, repo_root=ROOT):
    root = Path(repo_root).resolve()
    if Path(_git(root, "rev-parse", "--show-toplevel").strip()).resolve() != root:
        raise EvidenceError("Invalid repository root")
    candidate = Path(path or os.environ.get("EVIDENCE_STORE_DIR") or root / ".evidence-private")
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if "collector-state" in resolved.parts or ".git" in resolved.parts:
        raise EvidenceError("Evidence may not reside in collector-state or .git")
    worktrees = _git(root, "worktree", "list", "--porcelain")
    for block in worktrees.strip().split("\n\n"):
        lines = block.splitlines()
        if not lines or not lines[0].startswith("worktree "):
            continue
        wt = Path(lines[0][9:]).resolve()
        if resolved == wt or wt in resolved.parents:
            if wt != root or "branch refs/heads/collector-state" in lines:
                raise EvidenceError("Evidence may not reside in another or collector-state worktree")
    if resolved == root or resolved in root.parents:
        raise EvidenceError("Evidence may not be a repository root or ancestor")
    if root in resolved.parents:
        relative = resolved.relative_to(root)
        tracked = [Path(x) for x in _git(root, "ls-files", "-z").split("\0") if x]
        for file in tracked:
            if relative == file or relative in file.parents or any(
                    p != Path(".") and (relative == p or p in relative.parents) for p in file.parents):
                raise EvidenceError("Evidence path intersects a tracked directory or file")
        try:
            _git(root, "check-ignore", "--no-index", "-q", "--", relative.as_posix() + "/")
        except EvidenceError as exc:
            raise EvidenceError("Private in-repository path must be gitignored") from exc
    else:
        # External directory must not be nested in any other repository.
        for parent in (resolved, *resolved.parents):
            if (parent / ".git").exists():
                raise EvidenceError("External evidence path lies inside a git repository")
    return resolved


def validate_record(record):
    """Strict allowlist, bounded facts, no body fields, sensitive text or credentials."""
    if not isinstance(record, dict) or set(record) != RECORD_KEYS:
        raise EvidenceError("Unexpected evidence schema")
    if record["source_kind"] not in {"original", "alternative"}:
        raise EvidenceError("Invalid source kind")
    for key in ("original_url", "reviewed_source_url"):
        if record[key] is not None and not _valid_url(record[key]):
            raise EvidenceError("Unsafe evidence URL")
    if record["reviewed_source_url"] and (
            (record["source_kind"] == "original") != (record["original_url"] == record["reviewed_source_url"])):
        raise EvidenceError("Incorrect original/alternative provenance")
    if record["publisher"] is not None and (not isinstance(record["publisher"], str)
            or not 1 <= len(record["publisher"]) <= 120):
        raise EvidenceError("Invalid publisher")
    verified = record["publication_date_verified"]
    if type(verified) is not bool or record["publication_date_basis"] != (
            "publisher_metadata" if verified else "not_verified"):
        raise EvidenceError("Invalid publication date provenance")
    try:
        if verified:
            if date.fromisoformat(record["publication_date"]).isoformat() != record["publication_date"]:
                raise ValueError()
        elif record["publication_date"] is not None:
            raise ValueError()
        if record["fetched_at_utc"] is not None:
            stamp = datetime.fromisoformat(record["fetched_at_utc"])
            if stamp.utcoffset() is None:
                raise ValueError()
    except (ValueError, TypeError):
        raise EvidenceError("Invalid evidence timestamp") from None
    status, error, facts = record["evidence_status"], record["access_error"], record["facts"]
    if status not in {"available", "access_error", "no_facts"} or not isinstance(facts, list) or len(facts) > MAX_FACTS:
        raise EvidenceError("Invalid evidence status or facts")
    if status == "available":
        if error is not None or not facts or not all(record[k] for k in (
                "original_url", "reviewed_source_url", "publisher", "fetched_at_utc")):
            raise EvidenceError("Incomplete available evidence")
    elif facts or not isinstance(error, dict) or set(error) != {"code", "http_status"} or error["code"] not in ERROR_CODES:
        raise EvidenceError("Invalid access error")
    elif error["http_status"] is not None and (type(error["http_status"]) is not int or not 100 <= error["http_status"] <= 599):
        raise EvidenceError("Invalid HTTP status")
    ids = set()
    for fact in facts:
        if not isinstance(fact, dict) or set(fact) != {"id", "text", "numbers"}:
            raise EvidenceError("Unexpected fact schema")
        text = fact["text"]
        if not isinstance(text, str) or not 20 <= len(text) <= 200 or fact["numbers"] != _numbers(text):
            raise EvidenceError("Invalid fact or altered units")
        fid = hashlib.sha256((record["reviewed_source_url"] + "\n" + text).encode()).hexdigest()[:24]
        if fact["id"] != fid or fid in ids or not any(n["unit"] for n in fact["numbers"]):
            raise EvidenceError("Invalid or duplicate fact identity")
        ids.add(fid)
    if sum(len(f["text"]) for f in facts) > 600 or SENSITIVE.search(json.dumps(record, ensure_ascii=False)):
        raise EvidenceError("Unsafe or excessive evidence")
    return record


def save_evidence(record, *, directory=None, repo_root=ROOT):
    validate_record(record)
    folder = private_path(directory, repo_root=repo_root)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if private_path(folder, repo_root=repo_root) != folder or folder.stat().st_mode & 0o077:
        raise EvidenceError("Evidence directory must be private (0700)")
    name = hashlib.sha256(json.dumps([record["original_url"], record["reviewed_source_url"],
                                     record["source_kind"]]).encode()).hexdigest() + ".json"
    target = folder / name
    if target.is_symlink():
        raise EvidenceError("Evidence target may not be a symlink")
    private_path(target, repo_root=repo_root)
    fd, temp = tempfile.mkstemp(prefix=".evidence-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(record, out, ensure_ascii=False, indent=2)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, target)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return target
