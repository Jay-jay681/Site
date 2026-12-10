"""Tests for the shift and swap endpoints the web app uses."""
from core.apitest import ApiTestCase
from scheduling.models import SwapRequest


class MyShiftTests(ApiTestCase):
    def test_my_shifts_have_an_id(self):
        shift = self.make_shift(workers=[self.worker])
        rows = self.get("/know-your-shift", self.worker).json()
        self.assertEqual(rows[0]["id"], str(shift.id))
        self.assertEqual(rows[0]["site_id"], str(self.site.id))


class SiteShiftTests(ApiTestCase):
    def test_list_shifts_for_a_day_with_counts(self):
        shift = self.make_shift(hours_from_now=1, workers=[self.worker])
        start = shift.start_time.replace(hour=0, minute=0).isoformat()
        end = shift.start_time.replace(hour=23, minute=59).isoformat()
        res = self.client.get(f"/api/sites/{self.site.id}/shifts", {"start": start, "end": end}, **self.auth(self.admin))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()[0]["assigned"], 1)

    def test_workers_cannot_list_site_shifts(self):
        self.assertEqual(self.get(f"/sites/{self.site.id}/shifts", self.worker).status_code, 403)

    def test_shift_detail(self):
        shift = self.make_shift()
        res = self.get(f"/shifts/{shift.id}/detail", self.supervisor)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["name"], "Carpentry")

    def test_workers_on_a_shift_include_user_id(self):
        shift = self.make_shift(workers=[self.worker])
        rows = self.get(f"/shifts/{shift.id}/workers", self.admin).json()
        self.assertEqual(rows[0]["user_id"], str(self.worker.id))
        self.assertEqual(rows[0]["employee_id"], "EMP-1")

    def test_candidates_mark_busy_people(self):
        shift = self.make_shift()
        self.make_shift(hours_from_now=26, workers=[self.colleague])  # overlaps
        rows = {r["name"]: r for r in self.get(f"/shifts/{shift.id}/candidates?q=", self.admin).json()}
        self.assertIsNone(rows["Tunde Worker"]["busy"])
        self.assertIn("overlaps", rows["Bisi Colleague"]["busy"])


class SwapTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.shift = self.make_shift(workers=[self.worker])

    def request_swap(self):
        return self.post(f"/shifts/{self.shift.id}/swap-request", {"to_user_id": str(self.colleague.id)}, self.worker)

    def test_swap_candidates_are_colleagues_at_the_site(self):
        names = [r["name"] for r in self.get(f"/shifts/{self.shift.id}/swap-candidates", self.worker).json()]
        self.assertIn("Bisi Colleague", names)
        self.assertNotIn("Tunde Worker", names)

    def test_full_swap_flow_shows_in_each_list(self):
        swap_id = self.request_swap().json()["id"]

        sent = self.get("/my-swaps", self.worker).json()[0]
        self.assertEqual(sent["direction"], "sent")
        self.assertEqual(sent["shift"]["id"], str(self.shift.id))
        self.assertEqual(self.get("/my-swaps", self.colleague).json()[0]["direction"], "received")

        self.assertEqual(self.post(f"/shifts/{swap_id}/accept", user=self.colleague).status_code, 200)
        waiting = self.get("/swaps/to-approve", self.supervisor).json()
        self.assertEqual([s["id"] for s in waiting], [swap_id])

        self.assertEqual(self.post(f"/shifts/{swap_id}/approve", user=self.supervisor).status_code, 200)
        self.assertEqual(SwapRequest.objects.get().status, SwapRequest.Status.APPROVED)
        self.assertEqual(self.get("/swaps/to-approve", self.supervisor).json(), [])

    def test_decline(self):
        swap_id = self.request_swap().json()["id"]
        self.assertEqual(self.post(f"/shifts/{swap_id}/decline", user=self.colleague).status_code, 200)
