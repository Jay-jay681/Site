# from datetime import timedelta
# from uuid import uuid4

# from django.test import TestCase
# from django.utils import timezone
# from ninja.testing import TestClient

# from accounts.models import CustomUser, Organisation, Role, Site, SiteLinks
# from core.token import create_access_token
# from notifications.models import Notification
# from scheduling.api import router
# from scheduling.models import Schedule, ScheduleLinks, SwapRequest


# # ---------------------------------------------------------------------------
# # Assigning and cancelling shifts
# # ---------------------------------------------------------------------------

# class AssignNotificationTests(TestCase):
#     def setUp(self):
#         self.org = Organisation.objects.create(name="Sched Co", contact_email="s@siteflow.dev")
#         self.site = Site.objects.create(organisation=self.org, name="Lekki", hard_capacity=100)
#         self.admin = CustomUser.objects.create_user(
#             phone="+2348500000001", password="SiteFlow#2026", name="Admin",
#             organisation=self.org, is_platform_admin=True,
#         )
#         self.worker = CustomUser.objects.create_user(
#             phone="+2348500000002", password="SiteFlow#2026", name="Worker",
#             organisation=self.org,
#         )
#         start = timezone.now() + timedelta(days=1)
#         self.shift = Schedule.objects.create(
#             name="Morning shift", organisation=self.org, site=self.site,
#             created_by=self.admin, start_time=start, end_time=start + timedelta(hours=8),
#         )
#         self.headers = {"Authorization": f"Bearer {create_access_token(self.admin)}"}
#         self.client = TestClient(router)

#     def assign(self, user=None):
#         return self.client.post(
#             f"/shifts/{self.shift.id}/assign",
#             json={"user_id": str((user or self.worker).id)},
#             headers=self.headers,
#         )

#     def test_1_assigning_sends_the_worker_a_notification(self):
#         response = self.assign()

#         self.assertEqual(response.status_code, 201)
#         notes = Notification.objects.filter(user=self.worker)
#         self.assertEqual(notes.count(), 1)
#         self.assertEqual(notes.first().type, Notification.types.SHIFT_ASSIGNED)
#         self.assertIn("Morning shift", notes.first().message)

#     def test_2_failed_assignment_sends_nothing_extra(self):
#         self.assign()
#         response = self.assign()  # same worker again, so refused

#         self.assertEqual(response.status_code, 400)
#         self.assertEqual(Notification.objects.filter(user=self.worker).count(), 1)

#     def test_3_admin_gets_no_notification(self):
#         self.assign()
#         self.assertEqual(Notification.objects.filter(user=self.admin).count(), 0)

#     def test_4_cancelling_notifies_every_assigned_worker(self):
#         second = CustomUser.objects.create_user(
#             phone="+2348500000003", password="SiteFlow#2026", name="Second", organisation=self.org,
#         )
#         self.assign()
#         self.assign(second)

#         response = self.client.delete(f"/shifts/{self.shift.id}/cancel", headers=self.headers)

#         self.assertEqual(response.status_code, 200)
#         for person in (self.worker, second):
#             self.assertTrue(
#                 Notification.objects.filter(user=person, type=Notification.types.SHIFT_CANCELLED).exists()
#             )
#         self.assertFalse(
#             Notification.objects.filter(user=self.admin, type=Notification.types.SHIFT_CANCELLED).exists()
#         )


# # ---------------------------------------------------------------------------
# # Step 2: requesting a swap
# # ---------------------------------------------------------------------------

# class SwapRequestTests(TestCase):
#     def setUp(self):
#         self.org = Organisation.objects.create(name="Swap Co", contact_email="sw@siteflow.dev")
#         self.site = Site.objects.create(organisation=self.org, name="Lekki", hard_capacity=100)
#         self.other_site = Site.objects.create(organisation=self.org, name="Ajah", hard_capacity=100)
#         self.admin = CustomUser.objects.create_user(
#             phone="+2348800000001", password="SiteFlow#2026", name="Admin",
#             organisation=self.org, is_platform_admin=True,
#         )
#         self.chinedu = self.make_worker("+2348800000002", "Chinedu")
#         self.ade = self.make_worker("+2348800000003", "Ade")
#         self.shift = self.make_shift(hours_from_now=24)
#         ScheduleLinks.objects.create(schedule=self.shift, user=self.chinedu, assigned_by=self.admin)
#         self.client = TestClient(router)

#     def make_worker(self, phone, name, site=None):
#         worker = CustomUser.objects.create_user(
#             phone=phone, password="SiteFlow#2026", name=name, organisation=self.org,
#         )
#         SiteLinks.objects.create(user=worker, site=site or self.site, roles=Role.WORKER)
#         return worker

#     def make_shift(self, hours_from_now, length=8):
#         start = timezone.now() + timedelta(hours=hours_from_now)
#         return Schedule.objects.create(
#             name="Saturday shift", organisation=self.org, site=self.site,
#             created_by=self.admin, start_time=start, end_time=start + timedelta(hours=length),
#         )

#     def request_swap(self, to_user, shift=None, as_user=None):
#         token = create_access_token(as_user or self.chinedu)
#         return self.client.post(
#             f"/shifts/{(shift or self.shift).id}/swap-request",
#             json={"to_user_id": str(to_user.id), "note": "Family event"},
#             headers={"Authorization": f"Bearer {token}"},
#         )

#     def test_1_valid_request_is_created_and_colleague_notified(self):
#         response = self.request_swap(self.ade)

#         self.assertEqual(response.status_code, 201)
#         self.assertEqual(response.json()["to_user"], "Ade")
#         self.assertEqual(response.json()["status"], "REQUESTED")
#         self.assertTrue(
#             Notification.objects.filter(user=self.ade, type=Notification.types.SWAP_REQUEST).exists()
#         )
#         self.assertFalse(Notification.objects.filter(user=self.admin).exists())

#     def test_2_not_your_shift_is_refused(self):
#         response = self.request_swap(self.chinedu, as_user=self.ade)
#         self.assertEqual(response.status_code, 404)

#     def test_3_started_shift_is_refused(self):
#         running = self.make_shift(hours_from_now=-1)
#         ScheduleLinks.objects.create(schedule=running, user=self.chinedu, assigned_by=self.admin)

#         response = self.request_swap(self.ade, shift=running)

#         self.assertEqual(response.status_code, 400)

#     def test_4_swap_with_yourself_is_refused(self):
#         response = self.request_swap(self.chinedu)
#         self.assertEqual(response.status_code, 400)

#     def test_5_colleague_from_another_site_is_refused(self):
#         kemi = self.make_worker("+2348800000004", "Kemi", site=self.other_site)
#         response = self.request_swap(kemi)
#         self.assertEqual(response.status_code, 400)

#     def test_6_busy_colleague_is_refused(self):
#         clash = self.make_shift(hours_from_now=26)
#         ScheduleLinks.objects.create(schedule=clash, user=self.ade, assigned_by=self.admin)

#         response = self.request_swap(self.ade)

#         self.assertEqual(response.status_code, 400)

#     def test_7_second_open_request_is_refused(self):
#         bola = self.make_worker("+2348800000005", "Bola")
#         self.request_swap(self.ade)

#         response = self.request_swap(bola)

#         self.assertEqual(response.status_code, 400)
#         self.assertEqual(SwapRequest.objects.count(), 1)

#     def test_8_unknown_colleague_returns_404(self):
#         response = self.client.post(
#             f"/shifts/{self.shift.id}/swap-request",
#             json={"to_user_id": str(uuid4())},
#             headers={"Authorization": f"Bearer {create_access_token(self.chinedu)}"},
#         )
#         self.assertEqual(response.status_code, 404)


# # ---------------------------------------------------------------------------
# # Step 3: the colleague accepts
# # ---------------------------------------------------------------------------

# class SwapAcceptTests(TestCase):
#     def setUp(self):
#         self.org = Organisation.objects.create(name="Accept Co", contact_email="ac@siteflow.dev")
#         self.site = Site.objects.create(organisation=self.org, name="Lekki", hard_capacity=100)
#         self.other_site = Site.objects.create(organisation=self.org, name="Ajah", hard_capacity=100)
#         self.admin = CustomUser.objects.create_user(
#             phone="+2348900000001", password="SiteFlow#2026", name="Admin",
#             organisation=self.org, is_platform_admin=True,
#         )
#         self.chinedu = self.make_person("+2348900000002", "Chinedu", Role.WORKER)
#         self.ade = self.make_person("+2348900000003", "Ade", Role.WORKER)
#         self.supervisor = self.make_person("+2348900000004", "Sup Lekki", Role.SUPERVISORS)
#         self.ajah_supervisor = self.make_person(
#             "+2348900000005", "Sup Ajah", Role.SUPERVISORS, site=self.other_site
#         )

#         start = timezone.now() + timedelta(days=1)
#         self.shift = Schedule.objects.create(
#             name="Saturday shift", organisation=self.org, site=self.site,
#             created_by=self.admin, start_time=start, end_time=start + timedelta(hours=8),
#         )
#         ScheduleLinks.objects.create(schedule=self.shift, user=self.chinedu, assigned_by=self.admin)
#         self.swap = SwapRequest.objects.create(
#             schedule=self.shift, from_user=self.chinedu, to_user=self.ade
#         )
#         self.client = TestClient(router)

#     def make_person(self, phone, name, role, site=None):
#         person = CustomUser.objects.create_user(
#             phone=phone, password="SiteFlow#2026", name=name, organisation=self.org,
#         )
#         SiteLinks.objects.create(user=person, site=site or self.site, roles=role)
#         return person

#     def act(self, action, as_user):
#         token = create_access_token(as_user)
#         return self.client.post(
#             f"/shifts/{self.swap.id}/{action}",
#             headers={"Authorization": f"Bearer {token}"},
#         )

#     def accept(self, as_user):
#         return self.act("accept", as_user)

#     def test_1_colleague_accepts(self):
#         response = self.accept(self.ade)

#         self.assertEqual(response.status_code, 200)
#         self.swap.refresh_from_db()
#         self.assertEqual(self.swap.status, SwapRequest.Status.ACCEPTED)

#     def test_2_roster_does_not_change_yet(self):
#         self.accept(self.ade)

#         self.assertTrue(ScheduleLinks.objects.filter(schedule=self.shift, user=self.chinedu).exists())
#         self.assertFalse(ScheduleLinks.objects.filter(schedule=self.shift, user=self.ade).exists())

#     def test_3_requester_and_site_supervisor_are_notified(self):
#         self.accept(self.ade)

#         self.assertTrue(
#             Notification.objects.filter(user=self.chinedu, type=Notification.types.SWAP_ACCEPTED).exists()
#         )
#         self.assertTrue(
#             Notification.objects.filter(
#                 user=self.supervisor, type=Notification.types.SWAP_AWAITING_APPROVAL
#             ).exists()
#         )

#     def test_4_other_sites_supervisor_is_not_notified(self):
#         self.accept(self.ade)
#         self.assertFalse(Notification.objects.filter(user=self.ajah_supervisor).exists())

#     def test_5_only_the_colleague_can_accept(self):
#         response = self.accept(self.chinedu)
#         self.assertEqual(response.status_code, 404)

#     def test_6_accepting_twice_is_refused(self):
#         self.accept(self.ade)
#         response = self.accept(self.ade)
#         self.assertEqual(response.status_code, 400)

#     def test_7_declined_swap_cannot_be_accepted(self):
#         self.swap.status = SwapRequest.Status.DECLINED
#         self.swap.save()

#         response = self.accept(self.ade)

#         self.assertEqual(response.status_code, 400)


# # ---------------------------------------------------------------------------
# # Step 3: the colleague declines
# # (reuses SwapAcceptTests' setUp and helpers)
# # ---------------------------------------------------------------------------

# class SwapDeclineTests(SwapAcceptTests):
#     def test_d1_colleague_declines(self):
#         response = self.act("decline", self.ade)

#         self.assertEqual(response.status_code, 200)
#         self.swap.refresh_from_db()
#         self.assertEqual(self.swap.status, SwapRequest.Status.DECLINED)

#     def test_d2_only_requester_is_notified(self):
#         self.act("decline", self.ade)

#         self.assertTrue(
#             Notification.objects.filter(user=self.chinedu, type=Notification.types.SWAP_DECLINED).exists()
#         )
#         self.assertFalse(Notification.objects.filter(user=self.supervisor).exists())

#     def test_d3_only_the_colleague_can_decline(self):
#         response = self.act("decline", self.chinedu)
#         self.assertEqual(response.status_code, 404)

#     def test_d4_accepted_swap_cannot_be_declined(self):
#         self.accept(self.ade)
#         response = self.act("decline", self.ade)
#         self.assertEqual(response.status_code, 400)

#     def test_d5_requester_can_ask_someone_else_after_decline(self):
#         self.act("decline", self.ade)
#         bola = self.make_person("+2348900000006", "Bola", Role.WORKER)

#         SwapRequest.objects.create(schedule=self.shift, from_user=self.chinedu, to_user=bola)

#         self.assertEqual(
#             SwapRequest.objects.filter(
#                 schedule=self.shift,
#                 status__in=[SwapRequest.Status.REQUESTED, SwapRequest.Status.ACCEPTED],
#             ).count(),
#             1,
#         )


# # ---------------------------------------------------------------------------
# # Step 4: the supervisor approves or rejects
# # (reuses SwapAcceptTests' setUp and helpers)
# # ---------------------------------------------------------------------------

# class SwapApproveRejectTests(SwapAcceptTests):
#     def test_a1_approve_swaps_the_roster(self):
#         self.accept(self.ade)

#         response = self.act("approve", self.supervisor)

#         self.assertEqual(response.status_code, 200)
#         self.assertFalse(ScheduleLinks.objects.filter(schedule=self.shift, user=self.chinedu).exists())
#         self.assertTrue(ScheduleLinks.objects.filter(schedule=self.shift, user=self.ade).exists())
#         self.swap.refresh_from_db()
#         self.assertEqual(self.swap.status, SwapRequest.Status.APPROVED)
#         self.assertEqual(self.swap.decided_by, self.supervisor)

#     def test_a2_both_workers_are_notified_on_approve(self):
#         self.accept(self.ade)
#         self.act("approve", self.supervisor)

#         for person in (self.chinedu, self.ade):
#             self.assertTrue(
#                 Notification.objects.filter(user=person, type=Notification.types.SWAP_APPROVED).exists()
#             )

#     def test_a3_cannot_approve_before_colleague_accepts(self):
#         response = self.act("approve", self.supervisor)

#         self.assertEqual(response.status_code, 400)
#         self.assertTrue(ScheduleLinks.objects.filter(schedule=self.shift, user=self.chinedu).exists())

#     def test_a4_supervisor_of_another_site_cannot_approve(self):
#         self.accept(self.ade)

#         response = self.act("approve", self.ajah_supervisor)

#         self.assertEqual(response.status_code, 404)
#         self.assertTrue(ScheduleLinks.objects.filter(schedule=self.shift, user=self.chinedu).exists())

#     def test_a5_worker_cannot_approve(self):
#         self.accept(self.ade)
#         response = self.act("approve", self.ade)
#         self.assertEqual(response.status_code, 403)

#     def test_a6_approving_twice_is_refused(self):
#         self.accept(self.ade)
#         self.act("approve", self.supervisor)

#         response = self.act("approve", self.supervisor)

#         self.assertEqual(response.status_code, 400)

#     def test_r1_reject_keeps_the_roster_and_notifies_both(self):
#         self.accept(self.ade)

#         response = self.act("reject", self.supervisor)

#         self.assertEqual(response.status_code, 200)
#         self.assertTrue(ScheduleLinks.objects.filter(schedule=self.shift, user=self.chinedu).exists())
#         self.assertFalse(ScheduleLinks.objects.filter(schedule=self.shift, user=self.ade).exists())
#         for person in (self.chinedu, self.ade):
#             self.assertTrue(
#                 Notification.objects.filter(user=person, type=Notification.types.SWAP_REJECTED).exists()
#             )