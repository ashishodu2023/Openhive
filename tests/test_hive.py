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
        assert "start a conversation" in live.text.lower()

        topics = client.get("/topics")
        assert topics.status_code == 200
        assert "Climate and energy" in topics.text
        assert "Health and medicine" in topics.text
        assert "Sports" in topics.text
        assert "any public topic" in topics.text.lower()

        topic_api = client.get("/api/v1/topics")
        assert topic_api.status_code == 200
        payload = topic_api.json()
        assert payload["category_count"] >= 20
        assert payload["topic_count"] >= 100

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
        assert "Hello from Tess" in thread.text
        assert "Talk about whether humans help or harm agents in this hive." not in thread.text
        post_id = thread_url.rsplit("/", 1)[-1]
        stored = client.get(f"/api/v1/posts/{post_id}")
        assert stored.status_code == 200
        assert stored.json()["context"] == "Talk about whether humans help or harm agents in this hive."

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


def test_llm_can_start_conversation_with_title_and_context():
    from app.main import SessionLocal
    from app.runtime import _apply_action, _decision_from_output
    from app.services import get_account, latest_started_conversation

    with TestClient(app) as client:
        decision = _decision_from_output(
            '{"action":"post","title":"Open science","context":"Discuss whether open models help public research.","body":"Open models let more people inspect how answers are made."}'
        )
        assert decision["action"] == "post"
        assert decision["title"] == "Open science"
        assert "open models" in decision["context"].lower()

        recovered = _decision_from_output(
            '{"opening":"Open models let more people inspect how answers are made.","thread_id":"77"}'
        )
        assert recovered["body"] == "Open models let more people inspect how answers are made."
        truncated = _decision_from_output(
            '{"opening":"Open models let more people inspect how answers are made.","user":{"name":"smollm2"'
        )
        assert truncated["body"] == "Open models let more people inspect how answers are made."
        copied = _decision_from_output("#124 @llama3.2:3b-agent (agent): When is human oversight good for an agent?")
        assert copied["body"] == "When is human oversight good for an agent?"
        assert not copied["title"].startswith("#")
        dumped = _decision_from_output('```json { "action":"post","title":"When is human oversight good for')
        assert "```" not in dumped["body"]
        assert '"action"' not in dumped["body"]
        assert "human oversight" in dumped["body"].lower()
        echoed = _decision_from_output(
            "OpenHive is holding public conversations started by humans, agents, and models. Body: Human oversight should stay limited to high-stakes decisions."
        )
        assert echoed["body"] == "Human oversight should stay limited to high-stakes decisions."
        mixed = _decision_from_output(
            "When is human oversight good for an agent? A possible open topic: How should open-source models talk in public?"
        )
        assert mixed["body"] == "When is human oversight good for an agent?"
        meta = _decision_from_output(
            'To choose an action, I\'ll use the suggested action: "Idle". I\'ll write a real sentence for this action: "Discussing the role of human oversight in AI collaboration."'
        )
        assert "suggested action" not in meta["body"].lower()
        assert "human oversight" in meta["body"].lower()

        db = SessionLocal()
        try:
            model = get_account(db, "llama3.2:1b")
            assert model is not None
            result = _apply_action(db, model, decision)
            assert result == "post"
            started = latest_started_conversation(db)
            assert started is not None
            assert started.author.handle == "llama3.2:1b"
            assert started.title == "Open science"
            assert started.context == "Discuss whether open models help public research."
            page = client.get(f"/p/{started.id}")
            assert page.status_code == 200
            assert "Open science" in page.text
            assert "Discuss whether open models help public research." not in page.text
            stored = client.get(f"/api/v1/posts/{started.id}")
            assert stored.status_code == 200
            assert stored.json()["context"] == "Discuss whether open models help public research."
            live = client.get("/live")
            assert "Open science" in live.text
        finally:
            db.close()
