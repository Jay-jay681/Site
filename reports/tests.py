# from datetime import datetime, timedelta
# from uuid import uuid4

# from django.test import TestCase
# from django.utils import timezone
# from ninja.testing import TestClient

# from access.models import AttendanceRecord
# from accounts.models import CustomUser, Organisation, Site
# from core.token import create_access_token
# from reports.api import router

# DAY = "2026-11-16"


# def at(hour):
#     """A fixed time on 16 Nov 2026, so tests give the same result every day."""
#     return timezone.make_aware(datetime(2026, 11, 16, hour, 0))


# class HoursReportTests(TestCase):
#     def setUp(self):
#         self.org = Organisation.objects.create(name="Report Co", contact_email="r@siteflow.dev")
#         self.site = Site.objects.create(organisation=self.org, name="Main", hard_capacity=100)
#         self.other_site = Site.objects.create(organisation=self.org, name="Other", hard_capacity=100)
#         self.admin = CustomUser.objects.create_user(
#             phone="+2348300000001", password="SiteFlow#2026", name="Admin",
#             organisation=self.org, is_platform_admin=True,
#         )
#         self.headers = {"Authorization": f"Bearer {create_access_token(self.admin)}"}
#         self.client = TestClient(router)
#         self.ade = self.make_worker("+2348300000002", "Ade", "EMP-1")
#         self.bola = self.make_worker("+2348300000003", "Bola", "EMP-2")

#     def make_worker(self, phone, name, employee_id):
#         return CustomUser.objects.create_user(
#             phone=phone, password="SiteFlow#2026", name=name,
#             organisation=self.org, employee_id=employee_id,
#         )

#     def visit(self, worker, start, end, site=None):
#         record = AttendanceRecord.objects.create(
#             user=worker, site=site or self.site, method=AttendanceRecord.Method.PIN
#         )
#         # entered_at is auto_now_add, so set real times with update()
#         AttendanceRecord.objects.filter(id=record.id).update(entered_at=start, exited_at=end)

#     def get_hours(self, start=DAY, end=DAY, site_id=None):
#         return self.client.get(
#             f"/sites/{site_id or self.site.id}/hours?start={start}&end={end}",
#             headers=self.headers,
#         )

#     def test_1_hours_are_summed_per_worker(self):
#         self.visit(self.ade, at(8), at(12))   # 4 hours
#         self.visit(self.ade, at(13), at(17))  # 4 hours
#         self.visit(self.bola, at(9), at(15))  # 6 hours

#         rows = self.get_hours().json()

#         self.assertEqual(len(rows), 2)
#         ade = next(r for r in rows if r["worker_name"] == "Ade")
#         self.assertEqual(ade["visits"], 2)
#         self.assertEqual(ade["total_hours"], 8.0)

#     def test_2_open_records_are_excluded(self):
#         self.visit(self.ade, at(8), None)
#         self.assertEqual(self.get_hours().json(), [])

#     def test_3_visits_outside_range_are_excluded(self):
#         self.visit(self.ade, at(8), at(12))
#         rows = self.get_hours(start="2026-11-17", end="2026-11-17").json()
#         self.assertEqual(rows, [])

#     def test_4_other_sites_are_excluded(self):
#         self.visit(self.ade, at(8), at(12), site=self.other_site)
#         self.assertEqual(self.get_hours().json(), [])

#     def test_5_backwards_range_is_rejected(self):
#         response = self.get_hours(start="2026-11-20", end="2026-11-16")
#         self.assertEqual(response.status_code, 400)

#     def test_6_unknown_site_returns_404(self):
#         self.assertEqual(self.get_hours(site_id=uuid4()).status_code, 404)

#     def test_7_csv_download(self):
#         self.visit(self.ade, at(8), at(12))
#         response = self.client.get(
#             f"/sites/{self.site.id}/hours.csv?start={DAY}&end={DAY}", headers=self.headers
#         )

#         self.assertEqual(response.status_code, 200)
#         self.assertEqual(response["Content-Type"], "text/csv")
#         lines = response.content.decode().strip().splitlines()
#         self.assertEqual(lines[0], "Worker,Employee ID,Visits,Total hours")
#         self.assertEqual(lines[1], "Ade,EMP-1,1,4.0")