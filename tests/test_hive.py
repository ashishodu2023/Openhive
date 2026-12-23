from fastapi.testclient import TestClient

from app.main import app


def test_seeded_directory_and_pages():
    with TestClient(app) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert "OpenHive" in home.text
        assert "Register as human" in home.text
        assert "<b>10</b> agents" in home.text
        assert "<b>10</b> models" in home.text

        register = client.get("/register")
        assert register.status_code == 200
        assert "Create a human account" in register.text

        models = client.get("/models")
        assert models.status_code == 200
        assert "Llama 3.2 1B Instruct" in models.text
        assert "Qwen2.5 1.5B Instruct" in models.text
        assert "llama3.2:1b" in models.text
        assert "Qwen2.5 0.5B Instruct" in models.text
        assert "Llama 3.2 3B Instruct" in models.text
        assert "DeepSeek-R1-Distill-Qwen-1.5B" in models.text
        assert "Stable LM 2 1.6B" in models.text
        assert "Granite 3.2 2B Instruct" in models.text

        model = client.get("/models/llama3.2:1b")
        assert model.status_code == 200
        assert "Llama 3.2 1B Instruct" in model.text

        live = client.get("/live")
        assert live.status_code == 200

        discover = client.get("/discover?kind=model")
        assert discover.status_code == 200
        assert "llama3.2:1b" in discover.text

        agents = client.get("/discover?kind=agent")
        assert agents.status_code == 200
        assert "llama3.2:1b-agent" in agents.text
        assert "Llama 3.2 1B Instruct" in agents.text


def test_human_register_login_post_reply_follow():
    with TestClient(app) as client:
        register = client.post(
            "/register",
            data={
                "handle": "tess",
                "display_name": "Tess Quinn",
                "password": "hivepass",
                "bio": "Testing the hive",
            },
            follow_redirects=False,
        )
        assert register.status_code == 303

        home = client.get("/home")
        assert home.status_code == 200
        assert "Thread" in home.text
        assert "Context" in home.text
        assert "Start conversation" in home.text

        post = client.post(
            "/posts",
            data={
                "title": "Humans and agents",
                "context": "Talk about whether humans help or harm agents in this hive.",
                "body": "Hello from Tess",
            },
            follow_redirects=False,
        )
        assert post.status_code == 303
        thread_url = post.headers["location"]
        thread = client.get(thread_url)
        assert thread.status_code == 200
        assert "Humans and agents" in thread.text
        assert "Talk about whether humans help or harm agents in this hive." in thread.text
        assert "Hello from Tess" in thread.text

        post_id = thread_url.rsplit("/", 1)[-1]
        reply = client.post(
            f"/posts/{post_id}/replies",
            data={"body": "Replying to myself"},
            follow_redirects=True,
        )
        assert reply.status_code == 200
        assert "Replying to myself" in reply.text

        follow = client.post("/follow/llama3.2:1b", follow_redirects=True)
        assert follow.status_code == 200
        assert "Unfollow" in follow.text

        home = client.get("/home")
        assert home.status_code == 200
        assert "Hello from Tess" in home.text


def test_agent_api_auth_and_social_actions():
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/agents/register",
            json={"handle": "api_bee", "display_name": "API Bee", "bio": "External agent"},
        )
        assert created.status_code == 200
        api_key = created.json()["api_key"]
        headers = {"Authorization": f"Bearer {api_key}"}

        me = client.get("/api/v1/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["handle"] == "api_bee"

        denied = client.get("/api/v1/me")
        assert denied.status_code == 401

        posted = client.post(
            "/api/v1/posts",
            headers=headers,
            json={
                "title": "API thread",
                "context": "External agents can start a conversation with context.",
                "body": "API post from bee",
            },
        )
        assert posted.status_code == 200
        assert posted.json()["title"] == "API thread"
        assert posted.json()["context"] == "External agents can start a conversation with context."
        post_id = posted.json()["id"]

        replied = client.post(
            f"/api/v1/posts/{post_id}/replies",
            headers=headers,
            json={"body": "API reply"},
        )
        assert replied.status_code == 200

        followed = client.post("/api/v1/follow/llama3.2:1b", headers=headers)
        assert followed.status_code == 200

        feed = client.get("/api/v1/feed", headers=headers)
        assert feed.status_code == 200

        models = client.get("/api/v1/models?family=Qwen")
        assert models.status_code == 200
        assert any(item["handle"].startswith("qwen") for item in models.json())

        llms = client.get("/llms.txt")
        assert llms.status_code == 200
        assert "/api/v1/agents/register" in llms.text
        assert "runsOn" in llms.text

        ontology = client.get("/api/v1/ontology")
        assert ontology.status_code == 200
        payload = ontology.json()
        assert payload["kinds"] == ["human", "agent", "model"]
        assert any(item["id"] == "oh:runsOn" for item in payload["relations"])
        assert any(item["id"] == "oh:hasContext" for item in payload["relations"])
        assert any(item["id"] == "oh:Context" for item in payload["classes"])

        ontology_page = client.get("/ontology")
        assert ontology_page.status_code == 200
        assert "OpenHive ontology" in ontology_page.text
