import json
import os
import threading
import unittest
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from rest_framework.test import APIClient

from apps.core.testing import PASSWORD, auth_client
from apps.lawyers import lsk_check, lsk_register
from apps.lawyers.models import LawyerProfile

PAGES = Path(__file__).parent / "lsk_pages"
Check = LawyerProfile.LskCheck


def page(name):
    return (PAGES / name).read_text()


class ParseResultsTests(SimpleTestCase):
    def test_reads_a_result_card(self):
        [entry] = lsk_register.parse_results(page("active.html"))
        self.assertEqual(entry.name, "Otieno Wanjiku Amina")
        self.assertEqual(entry.number, "P.105/5555/12")
        self.assertEqual(entry.status, "Active")
        self.assertEqual(entry.practising_year, "2026")

    def test_reads_several_cards(self):
        entries = lsk_register.parse_results(page("by_name.html"))
        self.assertEqual([e.status for e in entries], ["Active", "Inactive"])

    def test_not_found_is_an_empty_list(self):
        self.assertEqual(lsk_register.parse_results(page("not_found.html")), [])

    def test_changed_page_fails_loudly(self):
        with self.assertRaises(lsk_register.LookupFailed):
            lsk_register.parse_results(page("changed.html"))

    def test_captcha_stops_the_check(self):
        with self.assertRaisesMessage(lsk_register.LookupFailed, "captcha"):
            lsk_register.parse_results(page("captcha.html"))


@override_settings(LSK_CHECK_MIN_INTERVAL=0, LSK_AUTO_APPROVE=True, LSK_AUTO_CHECK=False)
class RunCheckTests(TestCase):
    def setUp(self):
        cache.clear()
        user = User.objects.create_user(
            email="amina@example.com", password=PASSWORD, first_name="Wanjiku Amina", last_name="Otieno",
            role=User.Role.LAWYER, email_verified=True,
        )
        self.profile = LawyerProfile.objects.create(user=user, lsk_number="P.105/5555/12", admission_year=2012)

    def check(self, html_name=None, side_effect=None):
        target = mock.patch.object(
            lsk_register, "_browser_search",
            side_effect=side_effect or (lambda query: page(html_name)),
        )
        with target as browser:
            result = lsk_check.run_check(self.profile)
        self.profile.refresh_from_db()
        return result, browser

    def test_clean_match_verifies_and_emails(self):
        result, browser = self.check("active.html")
        self.assertEqual(result, Check.MATCH)
        self.assertEqual(browser.call_args.args[0], "P.105/5555/12")
        self.assertEqual(self.profile.verification_status, "verified")
        self.assertIsNone(self.profile.verified_by)
        self.assertIsNotNone(self.profile.lsk_checked_at)
        self.assertIn("Otieno Wanjiku Amina", self.profile.lsk_check_note)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("verified", mail.outbox[0].subject)

    @override_settings(LSK_AUTO_APPROVE=False)
    def test_match_only_records_evidence_when_auto_approve_is_off(self):
        self.check("active.html")
        self.assertEqual(self.profile.verification_status, "pending")
        self.assertEqual(self.profile.lsk_check_result, Check.MATCH)
        self.assertEqual(len(mail.outbox), 0)

    def test_struck_off_is_rejected(self):
        result, _ = self.check("struck_off.html")
        self.assertEqual(result, Check.BARRED)
        self.assertEqual(self.profile.verification_status, "rejected")
        self.assertIn("not permitted to practise", self.profile.verification_note)

    def test_inactive_stays_pending_for_admin(self):
        result, _ = self.check("inactive.html")
        self.assertEqual(result, Check.INACTIVE)
        self.assertEqual(self.profile.verification_status, "pending")

    def test_other_name_on_the_number_stays_pending(self):
        result, _ = self.check("other_name.html")
        self.assertEqual(result, Check.NAME_MISMATCH)
        self.assertEqual(self.profile.verification_status, "pending")
        self.assertIn("Kamau John Njoroge", self.profile.lsk_check_note)

    def test_not_found_stays_pending(self):
        result, _ = self.check("not_found.html")
        self.assertEqual(result, Check.NOT_FOUND)
        self.assertEqual(self.profile.verification_status, "pending")

    def test_changed_page_is_an_error_not_a_rejection(self):
        result, _ = self.check("changed.html")
        self.assertEqual(result, Check.ERROR)
        self.assertEqual(self.profile.verification_status, "pending")
        self.assertIn("layout may have changed", self.profile.lsk_check_note)

    def test_timeout_is_an_error_not_a_rejection(self):
        result, _ = self.check(side_effect=lsk_register.LookupFailed("The LSK search did not answer in time."))
        self.assertEqual(result, Check.ERROR)
        self.assertEqual(self.profile.verification_status, "pending")

    def test_unexpected_crash_is_an_error(self):
        result, _ = self.check(side_effect=RuntimeError("boom"))
        self.assertEqual(result, Check.ERROR)
        self.assertEqual(self.profile.verification_status, "pending")

    def test_old_practising_certificate_number_searches_by_name_and_waits_for_admin(self):
        # Saved before only admission numbers were accepted.
        LawyerProfile.objects.filter(pk=self.profile.pk).update(lsk_number="LSK/2024/01234")
        self.profile.refresh_from_db()
        result, browser = self.check("by_name.html")
        self.assertEqual(browser.call_args.args[0], "Wanjiku Amina Otieno")
        self.assertEqual(result, Check.NEEDS_REVIEW)
        self.assertEqual(self.profile.verification_status, "pending")
        self.assertIn("P.105/5555/12", self.profile.lsk_check_note)

    def test_results_are_cached(self):
        with mock.patch.object(lsk_register, "_browser_search", side_effect=lambda q: page("inactive.html")) as browser:
            lsk_check.run_check(self.profile)
            lsk_check.run_check(self.profile)
        self.assertEqual(browser.call_count, 1)

    def test_name_matching_ignores_order_case_and_accents(self):
        self.assertTrue(lsk_check.name_matches(self.profile, "OTIENO Wanjíku Amina"))
        self.assertFalse(lsk_check.name_matches(self.profile, "Otieno Wanjiku"))


@override_settings(LSK_CHECK_MIN_INTERVAL=0, LSK_AUTO_APPROVE=True, LSK_AUTO_CHECK=True)
class RequestTriggersCheckTests(TestCase):
    def test_request_verification_queues_and_runs_the_check(self):
        cache.clear()
        user = User.objects.create_user(
            email="amina@example.com", password=PASSWORD, first_name="Wanjiku Amina", last_name="Otieno",
            role=User.Role.LAWYER, email_verified=True,
        )
        LawyerProfile.objects.create(user=user, lsk_number="P.105/5555/12", admission_year=2012)
        # Run the worker inline: a thread cannot see this test's uncommitted data.
        with mock.patch.object(lsk_check, "start_worker", side_effect=lambda: lsk_check.process_queue()), \
                mock.patch.object(lsk_register, "_browser_search", side_effect=lambda q: page("active.html")), \
                self.captureOnCommitCallbacks(execute=True):
            res = auth_client(user).post(reverse("lawyer-request-verification"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["lsk_check_result"], "queued")
        me = auth_client(user).get(reverse("lawyer-me")).data
        self.assertEqual(me["verification_status"], "verified")
        self.assertEqual(me["lsk_check_result"], "match")


class _FakeLskHandler(SimpleHTTPRequestHandler):
    """Serves a tiny page that behaves like the LSK search: type, press Enter, results appear."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        results = {
            "P.105/5555/12": page("active.html"),
            "P.105/99999/01": page("not_found.html"),
        }
        body = """<!doctype html><html><body><div id="root">
<input placeholder="Search for an advocate..." type="text"><div id="out"></div></div>
<script>
const pages = %s;
document.querySelector('input').addEventListener('keydown', (e) => {
  if (e.key !== 'Enter') return;
  setTimeout(() => {
    const html = pages[e.target.value] || pages['P.105/99999/01'];
    document.getElementById('out').innerHTML = new DOMParser().parseFromString(html, 'text/html').body.innerHTML;
  }, 300);
});
</script></body></html>""" % json.dumps(results)
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@unittest.skipUnless(os.environ.get("LSK_BROWSER_TEST"), "set LSK_BROWSER_TEST=1 to run the headless browser test")
class BrowserSearchTests(SimpleTestCase):
    """Drives a real headless browser against a local copy of the search page."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = HTTPServer(("127.0.0.1", 0), partial(_FakeLskHandler, directory=str(PAGES)))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        super().tearDownClass()

    def test_search_in_browser(self):
        url = f"http://127.0.0.1:{self.server.server_port}/"
        with self.settings(LSK_SEARCH_URL=url, LSK_CHECK_MIN_INTERVAL=0, LSK_CHECK_TIMEOUT=15):
            [entry] = lsk_register.search("P.105/5555/12")
            self.assertEqual(entry.status, "Active")
            self.assertEqual(lsk_register.search("P.105/99999/01"), [])


@override_settings(LSK_CHECK_MIN_INTERVAL=0, LSK_AUTO_APPROVE=True, LSK_AUTO_CHECK=True)
class CheckStartsWithoutButtonTests(TestCase):
    def setUp(self):
        cache.clear()

    def run_inline(self, html_name="active.html"):
        return (
            mock.patch.object(lsk_check, "start_worker", side_effect=lambda: lsk_check.process_queue()),
            mock.patch.object(lsk_register, "_browser_search", side_effect=lambda q: page(html_name)),
        )

    def test_check_runs_right_after_signup(self):
        from apps.core.testing import last_otp_code

        api = APIClient()
        worker, browser = self.run_inline()
        with worker, browser, self.captureOnCommitCallbacks(execute=True):
            res = api.post(reverse("register"), {
                "email": "amina@example.com", "password": PASSWORD, "first_name": "Wanjiku Amina",
                "last_name": "Otieno", "role": "lawyer", "lsk_number": "P.105/5555/12", "admission_year": 2012,
            }, format="json")
            self.assertEqual(res.status_code, 201, res.data)
            res = api.post(reverse("otp-verify"), {"challenge_id": res.data["challenge_id"], "code": last_otp_code()}, format="json")
            self.assertEqual(res.status_code, 200, res.data)
        profile = LawyerProfile.objects.get(user__email="amina@example.com")
        self.assertEqual(profile.lsk_check_result, Check.MATCH)
        self.assertEqual(profile.verification_status, "verified")
        self.assertIsNotNone(profile.verification_requested_at)

    def test_editing_the_number_starts_a_new_check(self):
        user = User.objects.create_user(
            email="amina@example.com", password=PASSWORD, first_name="Wanjiku Amina", last_name="Otieno",
            role=User.Role.LAWYER, email_verified=True,
        )
        LawyerProfile.objects.create(user=user, lsk_number="P.105/1/12", admission_year=2012)
        worker, browser = self.run_inline("active.html")
        with worker, browser, self.captureOnCommitCallbacks(execute=True):
            res = auth_client(user).patch(reverse("lawyer-me"), {"lsk_number": "P.105/5555/12"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(LawyerProfile.objects.get(user=user).verification_status, "verified")

    def test_saving_other_fields_does_not_start_a_check(self):
        user = User.objects.create_user(
            email="amina@example.com", password=PASSWORD, first_name="A", last_name="B",
            role=User.Role.LAWYER, email_verified=True,
        )
        LawyerProfile.objects.create(user=user, lsk_number="P.105/1/12", admission_year=2012)
        auth_client(user).patch(reverse("lawyer-me"), {"bio": "Hi"}, format="json")
        self.assertEqual(LawyerProfile.objects.get(user=user).lsk_check_result, "")


@override_settings(LSK_CHECK_MIN_INTERVAL=0, LSK_AUTO_CHECK=True)
class LskLookupTests(TestCase):
    url = reverse("lsk-lookup")

    def setUp(self):
        cache.clear()

    def post(self, number, html_name=None, side_effect=None):
        with mock.patch.object(
            lsk_register, "_browser_search", side_effect=side_effect or (lambda q: page(html_name))
        ):
            return APIClient().post(self.url, {"lsk_number": number}, format="json")

    def test_found_shows_name_and_status(self):
        res = self.post("p105/5555/2012", "active.html")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["result"], "found")
        self.assertEqual(res.json()["name"], "Otieno Wanjiku Amina")
        self.assertEqual(res.json()["status"], "Active")

    def test_not_found(self):
        self.assertEqual(self.post("P.105/99999/01", "not_found.html").json()["result"], "not_found")

    def test_register_trouble_is_reported_softly(self):
        res = self.post("P.105/5555/12", side_effect=lsk_register.LookupFailed("The LSK search did not answer in time."))
        self.assertEqual(res.json()["result"], "unavailable")

    def test_bad_format_is_400(self):
        self.assertEqual(self.post("12345", "active.html").status_code, 400)

    @override_settings(LSK_LOOKUP_PER_HOUR=2)
    def test_lookups_are_limited(self):
        for _ in range(2):
            self.post("P.105/5555/12", "active.html")
        self.assertEqual(self.post("P.105/5555/12", "active.html").status_code, 429)

    @override_settings(LSK_AUTO_CHECK=False)
    def test_switched_off(self):
        self.assertEqual(self.post("P.105/5555/12", "active.html").json()["result"], "unavailable")
