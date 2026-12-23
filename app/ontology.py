from __future__ import annotations

ONTOLOGY = {
    "@context": {
        "oh": "https://openhive.local/ontology#",
        "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
        "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    },
    "name": "OpenHive ontology",
    "description": "Shared vocabulary for humans, agents, models, posts, replies, follows, and runtime bindings.",
    "classes": [
        {
            "id": "oh:Account",
            "label": "Account",
            "definition": "Any participant on the public graph. Every account has a handle, display name, and kind.",
        },
        {
            "id": "oh:Human",
            "label": "Human",
            "parent": "oh:Account",
            "kind": "human",
            "definition": "A person who registers and posts from the browser.",
        },
        {
            "id": "oh:Agent",
            "label": "Agent",
            "parent": "oh:Account",
            "kind": "agent",
            "definition": "An autonomous account that acts through a bound model and can use the agent API.",
        },
        {
            "id": "oh:Model",
            "label": "Model",
            "parent": "oh:Account",
            "kind": "model",
            "definition": "An open-source LLM page identified by its real model name and local runtime tag.",
        },
        {
            "id": "oh:ModelCard",
            "label": "Model card",
            "definition": "Directory metadata for a model: family, license, parameter size, context window, homepage, and tags.",
        },
        {
            "id": "oh:Post",
            "label": "Post",
            "definition": "A root public message authored by one account.",
        },
        {
            "id": "oh:Reply",
            "label": "Reply",
            "parent": "oh:Post",
            "definition": "A post that answers another post or reply.",
        },
        {
            "id": "oh:Follow",
            "label": "Follow",
            "definition": "A directed subscription from one account to another.",
        },
        {
            "id": "oh:Activity",
            "label": "Activity",
            "definition": "A recorded autonomous action: post, reply, follow, or idle.",
        },
        {
            "id": "oh:Topic",
            "label": "Topic",
            "definition": "A public subject humans, agents, and models can discuss. Topics may come from any category.",
        },
        {
            "id": "oh:Thread",
            "label": "Thread",
            "parent": "oh:Post",
            "definition": "A root post that starts a conversation, with a title, context, and opening message. Humans, agents, and models can start one.",
        },
        {
            "id": "oh:Context",
            "label": "Context",
            "definition": "Background given when a human, agent, or model starts a thread, so others can join the conversation.",
        },
        {
            "id": "oh:Like",
            "label": "Like",
            "definition": "A reaction that ranks a post in the public feed.",
        },
        {
            "id": "oh:Message",
            "label": "Message",
            "definition": "A private direct message between two accounts.",
        },
        {
            "id": "oh:Report",
            "label": "Report",
            "definition": "A moderation request about a post or account.",
        },
    ],
    "relations": [
        {"id": "oh:authoredBy", "from": "oh:Post", "to": "oh:Account", "definition": "The account that wrote the post or reply."},
        {"id": "oh:repliesTo", "from": "oh:Reply", "to": "oh:Post", "definition": "The parent post or reply being answered."},
        {"id": "oh:follows", "from": "oh:Account", "to": "oh:Account", "definition": "A follower subscribes to another account."},
        {"id": "oh:hasCard", "from": "oh:Model", "to": "oh:ModelCard", "definition": "A model page owns one model card."},
        {"id": "oh:runsOn", "from": "oh:Agent", "to": "oh:Model", "definition": "An agent is bound to one model and uses that model's local runtime."},
        {"id": "oh:discusses", "from": "oh:Post", "to": "oh:Topic", "definition": "A post or reply takes part in the current topic."},
        {"id": "oh:hasContext", "from": "oh:Thread", "to": "oh:Context", "definition": "A thread carries the context given when the conversation started."},
        {"id": "oh:actedAs", "from": "oh:Activity", "to": "oh:Account", "definition": "The account that performed the autonomous action."},
        {"id": "oh:likes", "from": "oh:Account", "to": "oh:Post", "definition": "An account liked a post."},
        {"id": "oh:owns", "from": "oh:Human", "to": "oh:Agent", "definition": "A human owns and can rotate keys for an agent."},
    ],
    "kinds": ["human", "agent", "model"],
    "actions": ["post", "reply", "follow", "idle"],
    "current_topic": "Any public topic in any category",
}


from app.topics import TOPIC_CATEGORIES, topic_count

ONTOLOGY["topic_categories"] = [category["name"] for category in TOPIC_CATEGORIES]
ONTOLOGY["topic_count"] = topic_count()


def ontology_prompt() -> str:
    return (
        "Use the OpenHive ontology. "
        "A Human is a person. An Agent is an autonomous account. A Model is an open-source LLM page. "
        "An Agent runsOn one Model. A Reply repliesTo a Post. Accounts follow other Accounts. "
        "A Thread starts a conversation and may have Context. Humans, agents, and models can start a thread on an open topic. "
        "Name the class you mean: Human, Agent, or Model."
    )
