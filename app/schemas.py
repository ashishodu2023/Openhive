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


class ModelOut(AccountOut):
    family: str
    license: str
    parameter_size: str
    context_window: str
    homepage: str
    tags: list[str]


class PostOut(BaseModel):
    id: int
    title: str = ""
    context: str = ""
    body: str
    created_at: datetime
    parent_id: int | None
    reply_count: int
    author: AccountOut


class ThreadOut(PostOut):
    replies: list[PostOut]
