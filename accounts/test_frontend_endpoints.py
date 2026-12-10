"""Tests for the account endpoints the web app uses: refresh, revoke, /me, invites, password check, summary."""
from accounts.models import Invitation, Role
from core.apitest import ApiTestCase
from core.token import create_access_token, create_refresh_token
from notifications.models import Notification


class AuthTests(ApiTestCase):
    def test_refresh_returns_new_tokens(self):
        res = self.post("/auth/refresh", {"refresh": create_refresh_token(self.worker)})
        self.assertEqual(res.status_code, 200)
        self.assertIn("access", res.json())

    def test_refresh_after_log_out_everywhere_is_refused(self):
        refresh = create_refresh_token(self.worker)
        self.assertEqual(self.post("/revoke", user=self.worker).status_code, 200)
        self.assertEqual(self.post("/auth/refresh", {"refresh": refresh}).status_code, 401)

    def test_access_token_is_not_a_refresh_token(self):
        res = self.post("/auth/refresh", {"refresh": create_access_token(self.worker)})
        self.assertEqual(res.status_code, 401)

    def test_verify_password(self):
        self.assertEqual(self.post("/auth/verify-password", {"password": "pass-12345!"}, self.supervisor).status_code, 200)
        self.assertEqual(self.post("/auth/verify-password", {"password": "wrong"}, self.supervisor).status_code, 400)


class ProfileTests(ApiTestCase):
    def test_platform_admin_sees_every_site(self):
        sites = self.get("/me", self.admin).json()["sites"]
        self.assertEqual([s["site_name"] for s in sites], ["Riverside"])
        self.assertEqual(sites[0]["role"], "PLATFORMADMIN")

    def test_worker_sees_only_linked_sites(self):
        sites = self.get("/me", self.worker).json()["sites"]
        self.assertEqual(sites[0]["role"], Role.WORKER)


class InviteTests(ApiTestCase):
    def invite(self, **extra):
        body = {"name": "New Person", "phone": "+2348011111111", "role": "WORKER", "site_id": str(self.site.id)}
        body.update(extra)
        return self.post("/invites", body, self.admin)

    def test_invite_returns_a_link_to_the_web_app(self):
        res = self.invite()
        self.assertEqual(res.status_code, 201)
        self.assertIn("/invite?token=", res.json()["invite_link"])

    def test_platform_admin_invite_has_no_site(self):
        res = self.invite(role="PLATFORMADMIN", site_id=None)
        self.assertEqual(res.status_code, 201)

    def test_list_shows_sent_invites(self):
        self.invite()
        rows = self.get("/invites", self.admin).json()
        self.assertEqual(rows[0]["name"], "New Person")
        self.assertEqual(rows[0]["site"], "Riverside")

    def test_workers_cannot_list_invites(self):
        self.assertEqual(self.get("/invites", self.worker).status_code, 403)

    def test_preview_then_accept(self):
        token = self.invite().json()["invite_link"].split("token=")[1]

        preview = self.get(f"/invites/preview?token={token}")
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.json()["site_name"], "Riverside")

        accepted = self.post("/invites/accept", {"token": token, "password": "a-Strong-pass-123"})
        self.assertEqual(accepted.status_code, 200)
        self.assertIn("access", accepted.json())
        self.assertEqual(Invitation.objects.get().status, Invitation.Status.ACCEPTED)
        # The link only works once.
        self.assertEqual(self.get(f"/invites/preview?token={token}").status_code, 400)

    def test_weak_password_is_a_400_not_a_crash(self):
        token = self.invite().json()["invite_link"].split("token=")[1]
        res = self.post("/invites/accept", {"token": token, "password": "123"})
        self.assertEqual(res.status_code, 400)

    def test_unknown_token(self):
        self.assertEqual(self.get("/invites/preview?token=nope").status_code, 404)


class SummaryTests(ApiTestCase):
    def test_counts(self):
        Notification.objects.create(user=self.worker, type="CERT_APPROVED", title="t", message="m")
        data = self.get("/me/summary", self.worker).json()
        self.assertEqual(data["unread_notifications"], 1)
        self.assertIsNone(data["on_site"])


class PeopleTests(ApiTestCase):
    def test_people_in_my_org_only(self):
        names = [p["name"] for p in self.get("/people?q=", self.worker).json()]
        self.assertIn("Bisi Colleague", names)
        self.assertNotIn("Tunde Worker", names)  # not me
        self.assertNotIn("Out Sider", names)     # other organisation

    def test_search(self):
        names = [p["name"] for p in self.get("/people?q=bisi", self.worker).json()]
        self.assertEqual(names, ["Bisi Colleague"])
