from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Canteen, Report


class ReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.canteen = Canteen.objects.create(name="Столовая")
        cls.other_canteen = Canteen.objects.create(name="Буфет")

    def setUp(self):
        self.payload = {"level": "high", "submission_id": str(uuid4())}
        self.reports_url = reverse("canteen-report", args=[self.canteen.pk])
        self.detail_url = reverse("canteen-detail", args=[self.canteen.pk])

    def submit(self, payload=None, *, url=None, client=None, **headers):
        return (client or self.client).post(
            url or self.reports_url,
            self.payload if payload is None else payload,
            content_type="application/json",
            **headers,
        )

    def test_retry_returns_same_report_and_conflicting_reuse_is_rejected(self):
        created = self.submit()
        self.assertEqual(created.status_code, 201)
        retried = self.submit()
        self.assertEqual(retried.status_code, 200)
        self.assertEqual(retried.json(), created.json())
        self.assertEqual(self.submit(dict(self.payload, level="low")).status_code, 409)
        other_url = reverse("canteen-report", args=[self.other_canteen.pk])
        self.assertEqual(self.submit(url=other_url).status_code, 409)
        self.assertEqual(Report.objects.count(), 1)

    def test_latest_vote_per_browser_and_timestamp_remains_after_expiry(self):
        self.assertIsNone(self.client.get(self.detail_url).json()["last_report_at"])
        self.submit(dict(self.payload, level="medium", submission_id=str(uuid4())))
        self.submit(dict(self.payload, submission_id=str(uuid4())))
        one_voter = self.client.get(self.detail_url).json()
        self.assertEqual(one_voter["occupancy_status"], "unknown")
        self.assertEqual(one_voter["fresh_report_count"], 1)

        # Give both matching reports the same timestamp to test the expiry boundary.
        now = timezone.now()
        Report.objects.filter(level="high").update(created_at=now)
        with patch("django.utils.timezone.now", return_value=now):
            last = self.submit(client=Client()).json()
        report = Report.objects.get(pk=last["id"])
        for age, expected in ((timedelta(minutes=9, seconds=59), "high"),
                              (timedelta(minutes=10), "unknown")):
            with patch("canteens.views.timezone.now", return_value=report.created_at + age):
                detail = self.client.get(self.detail_url).json()
                catalog = self.client.get(reverse("canteen-list")).json()
            self.assertEqual(detail["occupancy_status"], expected)
            self.assertEqual(detail["last_report_at"], last["created_at"])
            self.assertEqual(catalog[0], detail)
            self.assertEqual(catalog[1]["occupancy_status"], "unknown")
            self.assertEqual(detail["fresh_report_count"], 2 if expected == "high" else 0)

    def test_lone_dissent_cannot_override_majority_and_tie_stays_unconfirmed(self):
        voters = [Client() for _ in range(4)]
        for voter, level in zip(voters[:3], ("low", "low", "high")):
            self.submit({"level": level, "submission_id": str(uuid4())}, client=voter)
        majority = self.client.get(self.detail_url).json()
        self.assertEqual(majority["occupancy_status"], "low")
        self.assertEqual(majority["fresh_report_count"], 3)

        self.submit(client=voters[3])
        tie = self.client.get(self.detail_url).json()
        self.assertEqual(tie["occupancy_status"], "unknown")
        self.assertEqual(tie["fresh_report_count"], 4)

    def test_reports_without_browser_identity_do_not_count(self):
        Report.objects.create(canteen=self.canteen, level="high", submission_id=uuid4())
        detail = self.client.get(self.detail_url).json()
        self.assertEqual(detail["occupancy_status"], "unknown")
        self.assertEqual(detail["fresh_report_count"], 0)
        self.assertIsNotNone(detail["last_report_at"])

    def test_invalid_request_and_unknown_canteen(self):
        invalid = self.submit({"level": "unknown", "submission_id": 123})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(set(invalid.json()["error"]["fields"]), {"level", "submission_id"})
        malformed = self.submit("{")
        self.assertEqual(malformed.json()["error"]["code"], "invalid_json")
        self.assertEqual(self.submit(url=reverse("canteen-report", args=[999])).status_code, 404)
        self.assertFalse(Report.objects.exists())

    def test_form_supplies_csrf_token_without_requiring_login(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(self.submit(client=client).status_code, 403)
        client.get(reverse("frontend-home"))
        response = self.submit(client=client, HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
        self.assertEqual(response.status_code, 201)

    @override_settings(PAGES_ORIGINS=("https://project.github.io", "https://team.github.io"))
    def test_pages_reports_use_signed_voter_without_cross_site_cookies(self):
        creator = Client(enforce_csrf_checks=True)
        origin = "https://project.github.io"
        token_url = reverse("pages-voter-session")
        reports_url = reverse("pages-canteen-report", args=[self.canteen.pk])
        self.assertEqual(creator.get(token_url).status_code, 403)
        preflight = creator.options(reports_url, HTTP_ORIGIN=origin)
        self.assertEqual(preflight["Access-Control-Allow-Origin"], origin)
        self.assertIn("Authorization", preflight["Access-Control-Allow-Headers"])
        second_origin = creator.get(token_url, HTTP_ORIGIN="https://team.github.io")
        self.assertEqual(second_origin["Access-Control-Allow-Origin"], "https://team.github.io")
        self.assertEqual(creator.get(token_url, HTTP_ORIGIN="https://other.github.io").status_code, 403)
        self.assertEqual(self.submit(url=reports_url, HTTP_ORIGIN=origin).status_code, 401)

        for count in (1, 2):
            token = creator.get(token_url, HTTP_ORIGIN=origin).json()["token"]
            for _ in range(2):
                result = self.submit(
                    dict(self.payload, submission_id=str(uuid4())),
                    url=reports_url, client=creator,
                    HTTP_ORIGIN=origin, HTTP_AUTHORIZATION=f"Bearer {token}",
                )
                self.assertEqual(result.status_code, 201)
            self.assertEqual(self.client.get(self.detail_url).json()["fresh_report_count"], count)
        self.assertEqual(self.client.get(self.detail_url).json()["occupancy_status"], "high")
