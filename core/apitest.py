"""
Small helpers shared by the API tests: one organisation, one site, and people with each role.
Every test gets a fresh database, so these are created again for each test.
"""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import CustomUser, Organisation, Role, Site, SiteLinks
from core.token import create_access_token
from scheduling.models import Schedule, ScheduleLinks


class ApiTestCase(TestCase):
    def setUp(self):
        self.org = Organisation.objects.create(name="Apex", contact_email="apex@test.dev")
        self.other_org = Organisation.objects.create(name="Other", contact_email="other@test.dev")
        self.site = Site.objects.create(organisation=self.org, name="Riverside", hard_capacity=50)

        self.admin = self.make_user("+2348000000001", "Ada Admin", is_platform_admin=True)
        self.supervisor = self.make_user("+2348000000002", "Sola Super", role=Role.SUPERVISORS)
        self.worker = self.make_user("+2348000000003", "Tunde Worker", role=Role.WORKER, employee_id="EMP-1", trade="Carpenter")
        self.colleague = self.make_user("+2348000000004", "Bisi Colleague", role=Role.WORKER, employee_id="EMP-2", trade="Carpenter")
        self.outsider = CustomUser.objects.create_user(
            phone="+2348000000009", password="pass-12345!", name="Out Sider", organisation=self.other_org
        )

    def make_user(self, phone, name, role=None, **extra):
        user = CustomUser.objects.create_user(
            phone=phone, password="pass-12345!", name=name, organisation=self.org, **extra
        )
        if role:
            SiteLinks.objects.create(user=user, site=self.site, roles=role)
        return user

    def make_shift(self, hours_from_now=24, length=8, workers=()):
        start = timezone.now() + timedelta(hours=hours_from_now)
        shift = Schedule.objects.create(
            name="Carpentry", description="Level 4", organisation=self.org, site=self.site,
            created_by=self.admin, start_time=start, end_time=start + timedelta(hours=length),
        )
        for w in workers:
            ScheduleLinks.objects.create(schedule=shift, user=w, assigned_by=self.admin)
        return shift

    def auth(self, user):
        return {"HTTP_AUTHORIZATION": f"Bearer {create_access_token(user)}"}

    def get(self, url, user=None):
        return self.client.get(f"/api{url}", **(self.auth(user) if user else {}))

    def post(self, url, data=None, user=None):
        return self.client.post(
            f"/api{url}", data or {}, content_type="application/json", **(self.auth(user) if user else {})
        )
