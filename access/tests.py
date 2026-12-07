# """
# Tests for GET /sites/{site_id}/late-arrivals

# Put this file at access/test_late_arrivals.py
# Django finds any file named test*.py, so CI runs it automatically.
# Run locally:  python manage.py test access
# """

# from datetime import timedelta
# from uuid import uuid4

# from django.test import TestCase
# from django.utils import timezone
# from ninja.testing import TestClient

# from access.api import router
# from access.models import AttendanceRecord
# from accounts.models import CustomUser, Organisation, Role, Site, SiteLinks
# from core.token import create_access_token
# from scheduling.models import Schedule, ScheduleLinks


# class LateArrivalTests(TestCase):
#     def setUp(self):
#         self.org = Organisation.objects.create(
#             name="Test Construction", contact_email="late@siteflow.dev"
#         )
#         self.site = Site.objects.create(
#             organisation=self.org, name="Main Site", hard_capacity=100
#         )
#         self.other_site = Site.objects.create(
#             organisation=self.org, name="Other Site", hard_capacity=100
#         )

#         # the supervisor viewing the list (a platform admin for simplicity)
#         self.operator = CustomUser.objects.create_user(
#             phone="+2348100000001",
#             password="SiteFlow#2026",
#             name="Supervisor",
#             organisation=self.org,
#             is_platform_admin=True,
#         )
#         token = create_access_token(self.operator)
#         self.headers = {"Authorization": f"Bearer {token}"}

#         self.client = TestClient(router)
#         self.phone_counter = 10

#     # ---------- helpers ----------

#     def make_worker(self, name):
#         self.phone_counter += 1
#         worker = CustomUser.objects.create_user(
#             phone=f"+23481000000{self.phone_counter}",
#             password="SiteFlow#2026",
#             name=name,
#             organisation=self.org,
#             employee_id=f"EMP-{self.phone_counter}",
#         )
#         SiteLinks.objects.create(user=worker, site=self.site, roles=Role.WORKER)
#         return worker

#     def make_shift(self, started_minutes_ago, length_hours=8, site=None, is_active=True):
#         now = timezone.now()
#         start = now - timedelta(minutes=started_minutes_ago)
#         return Schedule.objects.create(
#             name="Shift",
#             organisation=self.org,
#             site=site or self.site,
#             created_by=self.operator,
#             start_time=start,
#             end_time=start + timedelta(hours=length_hours),
#             is_active=is_active,
#         )

#     def assign(self, worker, shift):
#         ScheduleLinks.objects.create(schedule=shift, user=worker, assigned_by=self.operator)

#     def clock_in(self, worker, site=None):
#         AttendanceRecord.objects.create(
#             user=worker, site=site or self.site, method=AttendanceRecord.Method.PIN
#         )

#     def get_late(self, site_id=None):
#         return self.client.get(
#             f"/sites/{site_id or self.site.id}/late-arrivals", headers=self.headers
#         )

#     def late_names(self, response):
#         return [row["worker_name"] for row in response.json()]

#     # ---------- tests ----------

#     def test_1_not_clocked_in_after_grace_is_late(self):
#         worker = self.make_worker("Ade Late")
#         self.assign(worker, self.make_shift(started_minutes_ago=20))

#         response = self.get_late()

#         self.assertEqual(response.status_code, 200)
#         self.assertEqual(self.late_names(response), ["Ade Late"])
#         self.assertGreaterEqual(response.json()[0]["minutes_late"], 19)

#     def test_2_clocked_in_worker_is_not_late(self):
#         worker = self.make_worker("Bola Present")
#         self.assign(worker, self.make_shift(started_minutes_ago=20))
#         self.clock_in(worker)

#         response = self.get_late()

#         self.assertEqual(response.status_code, 200)
#         self.assertEqual(response.json(), [])

#     def test_3_within_grace_period_is_not_late(self):
#         worker = self.make_worker("Chidi Grace")
#         self.assign(worker, self.make_shift(started_minutes_ago=5))

#         self.assertEqual(self.get_late().json(), [])

#     def test_4_shift_already_ended_is_not_late(self):
#         worker = self.make_worker("Dayo Ended")
#         self.assign(worker, self.make_shift(started_minutes_ago=600, length_hours=8))

#         self.assertEqual(self.get_late().json(), [])

#     def test_5_cancelled_shift_is_ignored(self):
#         worker = self.make_worker("Efe Cancelled")
#         self.assign(worker, self.make_shift(started_minutes_ago=20, is_active=False))

#         self.assertEqual(self.get_late().json(), [])

#     def test_6_shift_at_another_site_is_not_listed(self):
#         worker = self.make_worker("Femi Elsewhere")
#         self.assign(worker, self.make_shift(started_minutes_ago=20, site=self.other_site))

#         self.assertEqual(self.get_late().json(), [])

#     def test_7_clocked_in_at_wrong_site_is_still_late_here(self):
#         worker = self.make_worker("Gbenga Wrong Site")
#         self.assign(worker, self.make_shift(started_minutes_ago=20))
#         self.clock_in(worker, site=self.other_site)

#         self.assertEqual(self.late_names(self.get_late()), ["Gbenga Wrong Site"])

#     def test_8_only_late_workers_listed_when_mixed(self):
#         shift = self.make_shift(started_minutes_ago=30)
#         late = self.make_worker("Kemi Late")
#         present = self.make_worker("Lola Present")
#         self.assign(late, shift)
#         self.assign(present, shift)
#         self.clock_in(present)

#         self.assertEqual(self.late_names(self.get_late()), ["Kemi Late"])

#     def test_9_unknown_site_returns_404(self):
#         response = self.get_late(site_id=uuid4())
#         self.assertEqual(response.status_code, 404)
        
# class OvertimeTests(TestCase):
#     def setUp(self):
#         self.org = Organisation.objects.create(name="OT Co", contact_email="ot@siteflow.dev")
#         self.site = Site.objects.create(organisation=self.org, name="OT Site", hard_capacity=100)
#         self.operator = CustomUser.objects.create_user(
#             phone="+2348200000001", password="SiteFlow#2026", name="Supervisor",
#             organisation=self.org, is_platform_admin=True,
#         )
#         self.headers = {"Authorization": f"Bearer {create_access_token(self.operator)}"}
#         self.client = TestClient(router)
#         self.counter = 10

#     def worker_on_shift(self, name, started_minutes_ago, length_minutes, is_active=True):
#         """Make a worker, a shift, assign them, and clock them in at the shift start."""
#         self.counter += 1
#         worker = CustomUser.objects.create_user(
#             phone=f"+23482000000{self.counter}", password="SiteFlow#2026", name=name,
#             organisation=self.org, employee_id=f"OT-{self.counter}",
#         )
#         start = timezone.now() - timedelta(minutes=started_minutes_ago)
#         shift = Schedule.objects.create(
#             name="Shift", organisation=self.org, site=self.site, created_by=self.operator,
#             start_time=start, end_time=start + timedelta(minutes=length_minutes),
#             is_active=is_active,
#         )
#         ScheduleLinks.objects.create(schedule=shift, user=worker, assigned_by=self.operator)
#         record = AttendanceRecord.objects.create(
#             user=worker, site=self.site, method=AttendanceRecord.Method.PIN
#         )
#         # entered_at is auto_now_add, so set the real arrival time with update()
#         AttendanceRecord.objects.filter(id=record.id).update(entered_at=start)
#         return worker, record

#     def get_overtime(self, site_id=None):
#         return self.client.get(f"/sites/{site_id or self.site.id}/overtime", headers=self.headers)

#     def test_1_shift_ended_is_overtime(self):
#         self.worker_on_shift("Ade Over", started_minutes_ago=495, length_minutes=480)
#         rows = self.get_overtime().json()
#         self.assertEqual(len(rows), 1)
#         self.assertEqual(rows[0]["status"], "OVERTIME")
#         self.assertGreaterEqual(rows[0]["minutes"], 14)

#     def test_2_shift_ending_soon(self):
#         self.worker_on_shift("Bola Soon", started_minutes_ago=460, length_minutes=480)
#         rows = self.get_overtime().json()
#         self.assertEqual(len(rows), 1)
#         self.assertEqual(rows[0]["status"], "ENDING_SOON")

#     def test_3_shift_far_from_ending_not_listed(self):
#         self.worker_on_shift("Chidi Fine", started_minutes_ago=60, length_minutes=480)
#         self.assertEqual(self.get_overtime().json(), [])

#     def test_4_clocked_out_worker_not_listed(self):
#         _, record = self.worker_on_shift("Dayo Gone", started_minutes_ago=495, length_minutes=480)
#         record.exited_at = timezone.now()
#         record.save()
#         self.assertEqual(self.get_overtime().json(), [])

#     def test_5_cancelled_shift_ignored(self):
#         self.worker_on_shift("Efe Cancelled", started_minutes_ago=495, length_minutes=480, is_active=False)
#         self.assertEqual(self.get_overtime().json(), [])

#     def test_6_unknown_site_returns_404(self):
#         self.assertEqual(self.get_overtime(site_id=uuid4()).status_code, 404)