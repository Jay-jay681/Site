# from django.test import TestCase
# from ninja.testing import TestClient

# from accounts.api import router
# from accounts.models import CustomUser, Invitation, Organisation, Role, Site
# from notifications.models import Notification


# class InviteAcceptedNotificationTests(TestCase):
#     def setUp(self):
#         self.org = Organisation.objects.create(name="Invite Co", contact_email="i@siteflow.dev")
#         self.site = Site.objects.create(organisation=self.org, name="Lekki", hard_capacity=100)
#         self.admin = CustomUser.objects.create_user(
#             phone="+2348700000001", password="SiteFlow#2026", name="Admin",
#             organisation=self.org, is_platform_admin=True,
#         )
#         self.invite, self.raw_token = Invitation.issue(
#             name="New Worker",
#             phone="+2348700000002",
#             role=Role.WORKER,
#             organisation=self.org,
#             sites=self.site,
#             invited_by=self.admin,
#         )
#         self.client = TestClient(router)

#     def accept(self):
#         return self.client.post(
#             "/invites/accept",
#             json={"token": self.raw_token, "password": "Strong#Pass2026"},
#         )

#     def test_1_inviter_is_notified_when_invite_is_accepted(self):
#         response = self.accept()
#         print(response.json())
        

#         self.assertEqual(response.status_code, 200)
#         notes = Notification.objects.filter(user=self.admin, type=Notification.types.INVITE_ACCEPTED)
#         self.assertEqual(notes.count(), 1)
#         self.assertIn("New Worker", notes.first().message)
#         self.assertIn("Lekki", notes.first().message)

#     def test_2_failed_accept_sends_nothing(self):
#         self.accept()
#         second = self.accept()
#         print(second.json())
#         # same link again, so already used

#         self.assertNotEqual(second.status_code, 200)
#         self.assertEqual(
#             Notification.objects.filter(user=self.admin, type=Notification.types.INVITE_ACCEPTED).count(),
#             1,
#         )

#     def test_3_new_worker_does_not_get_this_notification(self):
#         self.accept()
        
#         new_user = CustomUser.objects.get(phone="+2348700000002")
#         self.assertFalse(Notification.objects.filter(user=new_user).exists())