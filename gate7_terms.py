"""Runtime permission-page snapshots only; never an article access exception."""
import re
import os
import time
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener
from evidence_fetch import (_NoRedirect, _valid_url, _robots, _host, AGENT,
                            AccessError, PAYWALL)

MAX_TERMS_BYTES = 2_000_000
# Explicit reviewed families, not a heuristic public-suffix calculation.
# archives.gov is the registry's explicit authority for federalregister.gov.
FAMILIES = frozenset(("eia.gov","energy.gov","ercot.com","europa.eu","www.gov.uk",
    "iea.org","sec.gov","archives.gov","weather.gov","cftc.gov","gie.eu",
    "nrc.gov","dot.gov","noaa.gov","bsee.gov","boem.gov","oilprice.com","world-nuclear.org","gcaptain.com"))
TERMS_ERRORS = frozenset(("invalid_permission_url","off_domain_redirect","redirect_limit",
    "missing_page","http_401","http_403","http_429","http_error","timeout",
    "network_error","response_too_large","unsupported_content","incomplete_response",
    "robots_denied","robots_unavailable","paywall","missing_clause","invalid_encoding",
    "snapshot_invalid","snapshot_write_failed","snapshot_verification_failed",
    "invalid_override","verified","not_attempted"))

class TermsError(ValueError):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def family(url):
    if not _valid_url(url):
        raise TermsError("invalid_permission_url")
    host = urlsplit(url).hostname.lower()
    matches = [root for root in FAMILIES if host == root or host.endswith("." + root)]
    if len(matches) != 1:
        raise TermsError("invalid_permission_url")
    return matches[0]


def check_redirect(url, location, root):
    target = urljoin(url, location or "")
    try:
        if not location or family(target) != root:
            raise TermsError("off_domain_redirect")
    except (ValueError, TypeError):
        raise TermsError("off_domain_redirect") from None
    return target


def http_read(url, limit, timeout=10, *, user_agent=None):
    """No redirects, auth, cookies, retries or compressed response bodies."""
    request = Request(url, headers={"User-Agent": user_agent or AGENT + "/1.0",
                                    "Accept": "text/html,text/plain",
                                    "Accept-Encoding": "identity"})
    try:
        with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            if response.status != 200:
                raise TermsError("incomplete_response")
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise TermsError("unsupported_content")
            length = response.headers.get("Content-Length")
            if length is not None:
                try:
                    size = int(length)
                except ValueError:
                    raise TermsError("incomplete_response") from None
                if size < 0:
                    raise TermsError("incomplete_response")
                if size > limit:
                    raise TermsError("response_too_large")
            else:
                size = None
            start = time.monotonic()
            body = bytearray()
            while True:
                if time.monotonic() - start > timeout:
                    raise TermsError("timeout")
                part = response.read(min(65536, limit + 1 - len(body)))
                if not part:
                    break
                body.extend(part)
                if len(body) > limit:
                    raise TermsError("response_too_large")
            if size is not None and size != len(body):
                raise TermsError("incomplete_response")
            return response.status, None, bytes(body)
    except HTTPError as exc:
        try:
            if exc.code in (301,302,303,307,308):
                return exc.code, exc.headers.get("Location"), b""
            if exc.code in (404,410):
                raise TermsError("missing_page") from None
            raise TermsError("http_" + str(exc.code) if exc.code in (401,403,429)
                             else "http_error") from None
        finally:
            exc.close()
    except (TimeoutError,):
        raise TermsError("timeout") from None
    except (URLError, OSError, HTTPException):
        raise TermsError("network_error") from None


class TermsFetcher:
    def __init__(self, transport=http_read, clock=time.monotonic, sleeper=time.sleep, contact=None):
        self.transport, self.clock, self.sleeper = transport, clock, sleeper
        self.next_at = {}
        self.robots = {}
        self.requests = 0
        self.stopped = {}
        self.retried = set()
        self.descriptive = set()
        raw = (os.environ.get("EVIDENCE_CONTACT_UA", "") if contact is None else contact)
        self.contact = raw.strip() if isinstance(raw,str) and len(raw)<=300 and not any(ord(c)<32 or ord(c)>126 for c in raw) else ""
        self.user_agent = AGENT + "/1.0 (permission-page audit" + ("; " + self.contact if self.contact else "") + ")"

    def request(self, url, limit, root, interval):
        if root in self.stopped:
            raise TermsError(self.stopped[root])
        wait = self.next_at.get(root, 0) - self.clock()
        if wait > 300:
            raise TermsError("robots_unavailable")
        if wait > 0:
            self.sleeper(wait)
        try:
            self.requests += 1
            try:
                if root in self.descriptive:
                    return self.transport(url,limit,user_agent=self.user_agent)
                return self.transport(url,limit)
            except TermsError as exc:
                # Exactly one transparent identification retry per family.
                # No browser spoofing, proxies, alternate paths or repeated retries.
                if exc.reason!="http_403" or root in self.retried:
                    raise
                self.retried.add(root)
                self.descriptive.add(root)
                if interval>300: raise
                self.sleeper(interval)
                self.requests += 1
                return self.transport(url,limit,user_agent=self.user_agent)
        except TermsError as exc:
            if exc.reason in ("http_401","http_403","http_429"):
                self.stopped[root] = exc.reason
            raise
        finally:
            self.next_at[root] = self.clock() + interval

    def robots_for(self, url, root, interval):
        origin = "https://" + urlsplit(url).netloc
        if origin not in self.robots:
            # A robots redirect is not a permission to skip the file.
            target = origin + "/robots.txt"
            try:
                for _ in range(4):
                    status, location, body = self.request(target, 256000, root, interval)
                    if status == 200:
                        text = body.decode("utf-8-sig")
                        if re.search(r"<(?:html|!doctype)\b", text, re.I):
                            raise TermsError("robots_unavailable")
                        self.robots[origin] = text
                        break
                    target = check_redirect(target, location, root)
                else:
                    raise TermsError("redirect_limit")
            except TermsError as exc:
                if exc.reason == "missing_page":
                    # Explicit 404/410: no robots file. All other errors fail closed.
                    self.robots[origin] = ""
                else:
                    raise
            except UnicodeError:
                raise TermsError("robots_unavailable") from None
        try:
            allowed, delay = _robots(self.robots[origin], url)
        except AccessError:
            raise TermsError("robots_unavailable") from None
        if not allowed:
            raise TermsError("robots_denied")
        if delay > 30:
            raise TermsError("robots_unavailable")
        return delay

    def fetch(self, grant):
        url = grant["permission_reference"]
        root = family(url)
        interval = max(2, grant["min_interval_seconds"])
        for _ in range(4):
            delay = self.robots_for(url, root, interval)
            if delay:
                self.next_at[root] = max(self.next_at.get(root,0), self.clock()+delay)
            status, location, body = self.request(url, MAX_TERMS_BYTES, root, max(delay,interval))
            if status != 200:
                url = check_redirect(url, location, root)
                continue
            if not body:
                raise TermsError("missing_page")
            if len(body) > MAX_TERMS_BYTES:
                raise TermsError("response_too_large")
            try:
                text = body.decode("utf-8")
            except UnicodeError:
                raise TermsError("invalid_encoding") from None
            if PAYWALL.search(re.sub(r"<[^>]*>", " ", text)):
                raise TermsError("paywall")
            return body
        raise TermsError("redirect_limit")
