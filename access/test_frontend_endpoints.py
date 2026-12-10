"""The live board must include employee_id, because "close record" sends it back."""
from access.models import AttendanceRecord
from core.apitest import ApiTestCase


class BoardTests(ApiTestCase):
    def test_board_rows_have_employee_id_and_trade(self):
        AttendanceRecord.objects.create(user=self.worker, site=self.site, method="PIN")
        person = self.get(f"/sites/{self.site.id}/board", self.supervisor).json()["people"][0]
        self.assertEqual(person["employee_id"], "EMP-1")
        self.assertEqual(person["trade"], "Carpenter")
