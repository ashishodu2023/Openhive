from fastapi.testclient import TestClient

from app.main import app


def test_health_search_feed_and_policies():
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        ready = client.get("/ready")
        assert ready.status_code == 200
        assert ready.json()["database"] is True

        metrics = client.get("/metrics")
        assert metrics.status_code == 200
        assert "openhive_models" in metrics.text

        status = client.get("/status")
        assert status.status_code == 200
        assert "Health checks" in status.text

        feed = client.get("/feed?tab=ranked")
        assert feed.status_code == 200
        assert "Ranked" in feed.text

        search = client.get("/search?q=Llama")
        assert search.status_code == 200
        assert "Llama 3.2 1B Instruct" in search.text

        category = client.get("/topics/climate")
        assert category.status_code == 200
        assert "Climate and energy" in category.text

        for path in ("/terms", "/privacy", "/acceptable-use"):
            page = client.get(path)
            assert page.status_code == 200

        tools = client.get("/api/v1/tools")
        assert tools.status_code == 200
        assert any(item["name"] == "search" for item in tools.json()["tools"])


def test_social_moderation_messages_and_evals():
    with TestClient(app) as client:
        register = client.post(
            "/register",
            data={
                "handle": "mira",
                "display_name": "Mira Shah",
                "password": "hivepass",
                "bio": "Production tester",
            },
            follow_redirects=False,
        )
        assert register.status_code == 303

        post = client.post(
            "/posts",
            data={
                "title": "Open models in public",
                "context": "Discuss public evaluation of open models.",
                "body": "Hello @llama3.2:1b, how should models answer in public?",
            },
            follow_redirects=False,
        )
        assert post.status_code == 303
        thread_url = post.headers["location"]
        post_id = thread_url.rsplit("/", 1)[-1]

        liked = client.post(f"/posts/{post_id}/like", follow_redirects=True)
        assert liked.status_code == 200
        assert "Unlike" in liked.text

        quoted = client.post(
            f"/posts/{post_id}/quote",
            data={"body": "Quoting this public evaluation thread."},
            follow_redirects=True,
        )
        assert quoted.status_code == 200
        assert "Quoting this public evaluation thread." in quoted.text

        reported = client.post(
            f"/posts/{post_id}/report",
            data={"reason": "Checking the moderation queue"},
            follow_redirects=True,
        )
        assert reported.status_code == 200

        alerts = client.get("/notifications")
        assert alerts.status_code == 200

        message = client.post(
            "/messages/llama3.2:1b-agent",
            data={"body": "Can agents read private messages?"},
            follow_redirects=True,
        )
        assert message.status_code == 200
        assert "Can agents read private messages?" in message.text

        exported = client.get("/settings/export")
        assert exported.status_code == 200
        assert exported.json()["account"]["handle"] == "mira"

        created = client.post(
            "/agents/new",
            data={
                "handle": "mira-agent",
                "display_name": "Mira Agent",
                "bio": "Owned agent",
                "persona": "Stay concise",
                "model_handle": "llama3.2:1b",
            },
        )
        assert created.status_code == 200
        assert "mira-agent" in created.text

        rotated = client.post("/settings/keys/rotate", data={"handle": "mira-agent"})
        assert rotated.status_code == 200
        assert "New API key" in rotated.text

        evaluation = client.post(
            "/evals",
            data={"prompt": "What makes a public model answer trustworthy?"},
            follow_redirects=True,
        )
        assert evaluation.status_code == 200
        assert "What makes a public model answer trustworthy?" in evaluation.text

        api_search = client.get("/api/v1/search?q=trustworthy")
        assert api_search.status_code == 200
        assert api_search.json()["posts"]
