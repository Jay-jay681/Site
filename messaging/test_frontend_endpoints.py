"""Tests for the messaging fields the web app uses: can_post and sender_id."""
from core.apitest import ApiTestCase
from messaging.models import Conversation


class InboxTests(ApiTestCase):
    def test_direct_chat_shows_sender_id_and_can_post(self):
        res = self.post(f"/direct-chat/{self.colleague.id}", {"content": "hi"}, self.worker)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["sender_id"], str(self.worker.id))

        inbox = self.get("/conversations", self.colleague).json()
        self.assertTrue(inbox[0]["can_post"])
        self.assertEqual(inbox[0]["members"], 2)

    def test_worker_cannot_post_in_a_broadcast(self):
        self.assertEqual(self.post(f"/sites/{self.site.id}/broadcast", user=self.supervisor).status_code, 201)
        convo = Conversation.objects.get(kind=Conversation.KIND.BROADCAST)
        inbox = {c["id"]: c for c in self.get("/conversations", self.worker).json()}
        self.assertFalse(inbox[str(convo.id)]["can_post"])
