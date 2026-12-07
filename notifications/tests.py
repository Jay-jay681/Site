# from uuid import uuid4

# from django.test import TestCase
# from ninja.testing import TestClient

# from accounts.models import CustomUser, Organisation
# from core.token import create_access_token
# from notifications.api import router
# from notifications.models import Notification
# from notifications.services import notify


# class NotificationInboxTests(TestCase):
#     def setUp(self):
#         org = Organisation.objects.create(name="Notif Co", contact_email="n@siteflow.dev")
#         self.me = CustomUser.objects.create_user(
#             phone="+2348400000001", password="SiteFlow#2026", name="Me", organisation=org
#         )
#         self.other = CustomUser.objects.create_user(
#             phone="+2348400000002", password="SiteFlow#2026", name="Other", organisation=org
#         )
#         self.headers = {"Authorization": f"Bearer {create_access_token(self.me)}"}
#         self.client = TestClient(router)

#     def send(self, user, title="Hello"):
#         return notify(user, Notification.types.SHIFT_ASSIGNED, title, "Test message")

#     def test_1_only_my_notifications_are_listed(self):
#         self.send(self.me, "Mine")
#         self.send(self.other, "Not mine")

#         rows = self.client.get("/", headers=self.headers).json()

#         self.assertEqual([r["title"] for r in rows], ["Mine"])

#     def test_2_unread_filter(self):
#         read = self.send(self.me, "Old")
#         read.is_read = True
#         read.save()
#         self.send(self.me, "New")

#         rows = self.client.get("/?unread=true", headers=self.headers).json()

#         self.assertEqual([r["title"] for r in rows], ["New"])

#     def test_3_unread_count(self):
#         self.send(self.me)
#         self.send(self.me)
#         self.send(self.other)

#         response = self.client.get("/unread-count", headers=self.headers)

#         self.assertEqual(response.json(), {"unread": 2})

#     def test_4_mark_one_as_read(self):
#         notification = self.send(self.me)

#         response = self.client.post(f"/{notification.id}/read", headers=self.headers)

#         self.assertEqual(response.status_code, 200)
#         notification.refresh_from_db()
#         self.assertTrue(notification.is_read)

#     def test_5_cannot_mark_someone_elses_notification(self):
#         theirs = self.send(self.other)

#         response = self.client.post(f"/{theirs.id}/read", headers=self.headers)

#         self.assertEqual(response.status_code, 404)
#         theirs.refresh_from_db()
#         self.assertFalse(theirs.is_read)

#     def test_6_unknown_notification_returns_404(self):
#         response = self.client.post(f"/{uuid4()}/read", headers=self.headers)
#         self.assertEqual(response.status_code, 404)

#     def test_7_read_all_only_touches_my_inbox(self):
#         self.send(self.me)
#         self.send(self.me)
#         theirs = self.send(self.other)

#         self.client.post("/read-all", headers=self.headers)

#         self.assertEqual(Notification.objects.filter(user=self.me, is_read=False).count(), 0)
#         theirs.refresh_from_db()
#         self.assertFalse(theirs.is_read)

#     def test_8_not_logged_in_is_refused(self):
#         response = self.client.get("/")
#         self.assertEqual(response.status_code, 401)