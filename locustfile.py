import os

from locust import HttpUser, between, task

PHONE = os.getenv("LOAD_PHONE")
PASSWORD = os.getenv("LOAD_PASSWORD")
SITE_ID = os.getenv("LOAD_SITE_ID")


class Supervisor(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        response = self.client.post(
            "/api/auth/login", json={"phone": PHONE, "password": PASSWORD}
        )
        token = response.json()["access"]
        self.client.headers["Authorization"] = f"Bearer {token}"

    @task(3)
    def live_board(self):
        self.client.get(f"/api/sites/{SITE_ID}/board", name="board")

    @task(2)
    def late_arrivals(self):
        self.client.get(f"/api/sites/{SITE_ID}/late-arrivals", name="late-arrivals")

    @task(1)
    def my_profile(self):
        self.client.get("/api/me", name="me")