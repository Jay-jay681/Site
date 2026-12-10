"""Tests for the certificate endpoints the web app uses."""
from datetime import timedelta

from django.utils import timezone

from certifications.models import Certification, CertificationResponse
from core.apitest import ApiTestCase


class CertificateTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.type = Certification.objects.create(
            name="Working at Heights", required_for_trade="Carpenter", organisation=self.org, created_by=self.admin
        )

    def submit(self):
        expires = (timezone.now() + timedelta(days=365)).isoformat()
        return self.post(f"/certificate-response/{self.type.id}", {"expiration_date": expires, "certificate_number": "WAH-1"}, self.worker)

    def test_workers_can_list_types(self):
        rows = self.get("/certification-types", self.worker).json()
        self.assertEqual(rows[0]["required_for_trade"], "Carpenter")

    def test_submit_then_see_it_in_my_certificates(self):
        self.assertEqual(self.submit().status_code, 201)
        mine = self.get("/my-certificates", self.worker).json()
        self.assertEqual(mine[0]["certification"], "Working at Heights")
        self.assertEqual(mine[0]["status"], "PENDING")

    def test_review_queue_has_ids_so_admin_can_approve(self):
        self.submit()
        row = self.get("/certificate-responses", self.admin).json()[0]
        res = self.post(f"/certificate-response/{row['id']}/accept-admin", user=self.admin)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(CertificationResponse.objects.get().status, "APPROVED")

    def test_required_certificates_show_on_my_shifts(self):
        self.make_shift(workers=[self.worker])
        rows = self.get("/know-your-shift", self.worker).json()
        self.assertEqual(rows[0]["required_certifications"], ["Working at Heights"])
