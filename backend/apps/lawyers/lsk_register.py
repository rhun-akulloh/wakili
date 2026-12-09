"""Look advocates up on the public LSK "Search Advocate" page.

The LSK has no public API, so this drives the search page in a headless browser and reads
the result cards. Everything that depends on the page's markup lives in this file:
if the LSK changes its site, fix the selectors here and update the sample pages in
tests/lsk_pages/.

Rules this module follows:
- one lookup at a time, with a pause between lookups (see LSK_CHECK_MIN_INTERVAL);
- an honest user agent (LSK_CHECK_USER_AGENT);
- it never tries to get past a captcha, a login or any other access control. If one
  appears, the lookup stops and the lawyer is left for an admin.
"""

import re
import threading
import time
from dataclasses import dataclass
from html.parser import HTMLParser

from django.conf import settings

SEARCH_INPUT = 'input[placeholder="Search for an advocate..."]'
RESULT_CARD_CLASS = "SearchResultcard"
NOT_FOUND_TEXT = "Advocate not found"
CAPTCHA_MARKERS = ("g-recaptcha", "recaptcha/api", "hcaptcha", "cf-turnstile", "challenges.cloudflare.com")


class LookupFailed(Exception):
    """The register could not be read. The caller leaves the lawyer for an admin."""


@dataclass(frozen=True)
class RegisterEntry:
    name: str
    number: str
    status: str
    practising_year: str = ""


class _ResultPageParser(HTMLParser):
    """Collects the text of each result card, in order, as a flat list of strings."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self._depth = 0  # div depth inside the current card, 0 when outside
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag != "div":
            return
        if self._depth:
            self._depth += 1
            return
        classes = (dict(attrs).get("class") or "").split()
        if RESULT_CARD_CLASS in classes:
            self._depth = 1
            self.cards.append([])

    def handle_endtag(self, tag):
        if tag == "div" and self._depth:
            self._depth -= 1

    def handle_data(self, data):
        data = " ".join(data.split())
        if not data:
            return
        self.text.append(data)
        if self._depth:
            self.cards[-1].append(data)


def _value_after(parts, label):
    try:
        return parts[parts.index(label) + 1]
    except (ValueError, IndexError):
        return ""


def parse_results(html):
    """Turn a search result page into entries. [] means the register said "not found".

    Raises LookupFailed when the page has neither result cards nor the not-found message,
    which usually means the LSK changed its page or something blocked the search.
    """
    lowered = html.lower()
    if any(marker in lowered for marker in CAPTCHA_MARKERS):
        raise LookupFailed("The LSK page asked for a captcha, so the check was stopped.")
    parser = _ResultPageParser()
    parser.feed(html)
    if not parser.cards:
        if NOT_FOUND_TEXT.lower() in " ".join(parser.text).lower():
            return []
        raise LookupFailed("The LSK page did not show results or a not-found message. Its layout may have changed.")
    entries = []
    for parts in parser.cards:
        # Card text starts with the name, then the admission number.
        if len(parts) < 2:
            raise LookupFailed("A result on the LSK page was missing its name or number.")
        entries.append(
            RegisterEntry(
                name=parts[0],
                number=parts[1],
                status=_value_after(parts, "Practicing Status"),
                practising_year=_value_after(parts, "Practicing Year"),
            )
        )
    return entries


_site_lock = threading.Lock()
_last_hit = 0.0


def _browser_search(query):
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise LookupFailed("Playwright is not installed on the server, so the register could not be checked.") from exc

    timeout_ms = int(settings.LSK_CHECK_TIMEOUT * 1000)
    launch = {"headless": True}
    if settings.LSK_BROWSER_PATH:
        launch["executable_path"] = settings.LSK_BROWSER_PATH
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(**launch)
            try:
                page = browser.new_page(user_agent=settings.LSK_CHECK_USER_AGENT)
                page.set_default_timeout(timeout_ms)
                page.goto(settings.LSK_SEARCH_URL, wait_until="domcontentloaded")
                page.fill(SEARCH_INPUT, query)
                page.press(SEARCH_INPUT, "Enter")
                page.locator(f".{RESULT_CARD_CLASS}").or_(page.get_by_text(NOT_FOUND_TEXT)).first.wait_for()
                page.wait_for_timeout(500)  # let the rest of the list render
                return page.content()
            finally:
                browser.close()
    except PlaywrightTimeout as exc:
        raise LookupFailed("The LSK search did not answer in time.") from exc
    except PlaywrightError as exc:
        raise LookupFailed(f"The LSK search could not be opened ({str(exc).splitlines()[0][:150]}).") from exc


def search(query):
    """Search the register for a name or admission number, politely, one lookup at a time."""
    global _last_hit
    query = re.sub(r"\s+", " ", query).strip()
    with _site_lock:
        wait = settings.LSK_CHECK_MIN_INTERVAL - (time.monotonic() - _last_hit)
        if wait > 0:
            time.sleep(wait)
        try:
            html = _browser_search(query)
        finally:
            _last_hit = time.monotonic()
    return parse_results(html)
