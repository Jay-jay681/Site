# from datetime import timedelta

# from django.test import TestCase
# from django.utils import timezone
# from ninja.testing import TestClient

# from accounts.models import CustomUser, Organisation
# from certifications.api import router
# from certifications.models import Certification, CertificationResponse
# from core.token import create_access_token
# from notifications.models import Notification


# class CertificateReviewNotificationTests(TestCase):
#     def setUp(self):
#         self.org = Organisation.objects.create(name="Cert Co", contact_email="c@siteflow.dev")
#         self.admin = CustomUser.objects.create_user(
#             phone="+2348600000001", password="SiteFlow#2026", name="Admin",
#             organisation=self.org, is_platform_admin=True,
#         )
#         self.worker = CustomUser.objects.create_user(
#             phone="+2348600000002", password="SiteFlow#2026", name="Worker",
#             organisation=self.org,
#         )
#         self.cert_type = Certification.objects.create(
#             name="Working at Height", description="", organisation=self.org, created_by=self.admin,
#         )
#         self.submission = CertificationResponse.objects.create(
#             name=self.worker,
#             certification=self.cert_type,
#             expiration_date=timezone.now() + timedelta(days=365),
#             type="Certificate",
#             certificate_number="WAH-1",
#         )
#         self.headers = {"Authorization": f"Bearer {create_access_token(self.admin)}"}
#         self.client = TestClient(router)

#     def worker_notes(self, kind):
#         return Notification.objects.filter(user=self.worker, type=kind)

#     def test_1_approving_notifies_the_worker(self):
#         response = self.client.post(
#             f"/certificate-response/{self.submission.id}/accept-admin", headers=self.headers
#         )

#         self.assertEqual(response.status_code, 200)
#         self.assertEqual(self.worker_notes(Notification.types.CERT_APPROVED).count(), 1)
#         self.assertIn("Working at Height", self.worker_notes(Notification.types.CERT_APPROVED).first().message)

#     def test_2_rejecting_notifies_the_worker(self):
#         response = self.client.post(
#             f"/certificate-response/{self.submission.id}/reject-admin", headers=self.headers
#         )

#         self.assertEqual(response.status_code, 200)
#         self.assertEqual(self.worker_notes(Notification.types.CERT_REJECTED).count(), 1)

#     def test_3_admin_does_not_get_the_notification(self):
#         self.client.post(
#             f"/certificate-response/{self.submission.id}/accept-admin", headers=self.headers
#         )
#         self.assertEqual(Notification.objects.filter(user=self.admin).count(), 0)

#     def test_4_reviewing_twice_sends_only_one_notification(self):
#         url = f"/certificate-response/{self.submission.id}/accept-admin"
#         self.client.post(url, headers=self.headers)
#         second = self.client.post(url, headers=self.headers)  # no longer pending

#         self.assertEqual(second.status_code, 404)
#         self.assertEqual(self.worker_notes(Notification.types.CERT_APPROVED).count(), 1)