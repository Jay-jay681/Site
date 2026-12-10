"""Tests for the messaging fields the web app uses: can_post and sender_id."""
from core.apitest import ApiTestCase
from messaging.models import Conversation


class InboxTests(ApiTestCase):
    def test_direct_chat_shows_sender_id_and_can_post(self):
        res = self.post(f"/direct-chat/{self.colleague.id}", {"content": "hi"}, self.worker)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["sender_id"], str(self.worker.id))
        self.assertEqual(res.json()["conversation_id"], str(Conversation.objects.get().id))

        inbox = self.get("/conversations", self.colleague).json()
        self.assertTrue(inbox[0]["can_post"])
        self.assertEqual(inbox[0]["members"], 2)

    def test_worker_cannot_post_in_a_broadcast(self):
        self.assertEqual(self.post(f"/sites/{self.site.id}/broadcast", user=self.supervisor).status_code, 201)
        convo = Conversation.objects.get(kind=Conversation.KIND.BROADCAST)
        inbox = {c["id"]: c for c in self.get("/conversations", self.worker).json()}
        self.assertFalse(inbox[str(convo.id)]["can_post"])

    def test_reply_in_an_existing_chat(self):
        first = self.post(f"/direct-chat/{self.colleague.id}", {"content": "hi"}, self.worker).json()
        res = self.post(f"/conversation/{first['conversation_id']}/messages", {"content": "hello back"}, self.colleague)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["content"], "hello back")

    def test_worker_gets_403_sending_in_a_broadcast(self):
        self.post(f"/sites/{self.site.id}/broadcast", user=self.supervisor)
        convo = Conversation.objects.get(kind=Conversation.KIND.BROADCAST)
        res = self.post(f"/conversation/{convo.id}/messages", {"content": "can I?"}, self.worker)
        self.assertEqual(res.status_code, 403)

    def test_second_direct_message_reuses_the_chat(self):
        self.post(f"/direct-chat/{self.colleague.id}", {"content": "one"}, self.worker)
        res = self.post(f"/direct-chat/{self.colleague.id}", {"content": "two"}, self.worker)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Conversation.objects.count(), 1)
