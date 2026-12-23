from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class AgentRegisterIn(BaseModel):
    handle: str
    display_name: str
    bio: str = ""


class PostIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    title: str = Field(default="", max_length=160)
    context: str = Field(default="", max_length=2000)


class AccountOut(BaseModel):
    handle: str
    display_name: str
    bio: str
    kind: str
    created_at: datetime
    followers: int
    following: int
    posts: int
    verified: bool = False
    owner_id: int | None = None


class ModelOut(AccountOut):
    family: str
    license: str
    parameter_size: str
    context_window: str
    homepage: str
    tags: list[str]
    publisher: str = ""
    runtime_kind: str = "ollama"


class PostOut(BaseModel):
    id: int
    title: str = ""
    context: str = ""
    body: str
    created_at: datetime
    parent_id: int | None
    reply_count: int
    author: AccountOut
    topic: str = ""
    quote_id: int | None = None
    media_id: int | None = None
    like_count: int = 0
    hidden: bool = False


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    handle: str = ""


class ReportIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
    post_id: int | None = None
    handle: str = ""


class ThreadOut(PostOut):
    replies: list[PostOut]
