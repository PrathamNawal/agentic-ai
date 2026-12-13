"""Data contracts between the agents, the store and the interfaces."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class RunState(str, Enum):
    ASSIGNED = "assigned"
    RESEARCHING = "researching"
    DRAFTING = "drafting"
    EDITING = "editing"
    AWAITING_APPROVAL = "awaiting_approval"
    REWORKING = "reworking"
    APPROVED = "approved"
    KILLED = "killed"
    FAILED = "failed"


# ---------- Research ----------

class Source(BaseModel):
    id: str = Field(description="Short id such as s1")
    url: str
    title: str
    publisher: str = ""
    fetched_text: str = Field(default="", description="Page text the claims were checked against")


class Claim(BaseModel):
    id: str = Field(description="Short id such as c1")
    text: str = Field(description="One fact, in one short sentence")
    source_ids: list[str] = Field(default_factory=list)
    quote: str = Field(default="", description="Exact words from a source that support the claim")
    speaker: str = Field(default="", description="Who is quoted, or 'unnamed', or empty if not a quote")
    single_source: bool = False


class ResearchBrief(BaseModel):
    claims: list[Claim] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)


# ---------- Writing and editing ----------

class Paragraph(BaseModel):
    text: str
    claim_ids: list[str] = Field(default_factory=list)


class Draft(BaseModel):
    headline: str
    dateline: str
    intro: Paragraph
    body: list[Paragraph] = Field(default_factory=list)
    closing: Paragraph


class Flag(BaseModel):
    severity: Literal["high", "medium", "info"]
    type: str = Field(description="Short label, such as 'Unnamed source' or 'Claim with no source'")
    where: str = Field(default="", description="Where in the article: headline, intro, paragraph 2, closing")
    text: str = Field(description="What the editor should check")
    claim_id: str = ""


class EditedArticle(BaseModel):
    article: Draft
    flags: list[Flag] = Field(default_factory=list)
    edits_made: list[str] = Field(default_factory=list)


# ---------- Decisions ----------

AgentName = Literal["researcher", "writer", "editor"]


class Assignment(BaseModel):
    topic: str
    angle: str = ""
    domain: str = "civic"
    source_urls: list[str] = Field(default_factory=list)


# ---------- Improvement loop ----------

class HarnessEdit(BaseModel):
    path: str = Field(description="Harness file path, such as editor/risk-checklist.md")
    content: str = Field(description="The full new content of that file")


class Candidate(BaseModel):
    kind: Literal["general", "domain"]
    rationale: str
    edits: list[HarnessEdit]


class Composition(BaseModel):
    root_cause: str
    confidence: Literal["high", "medium", "low"]
    agent: AgentName
    edits: list[HarnessEdit]
    lesson: str = Field(description="One or two sentences for future stories of this type")


class Choice(BaseModel):
    choice: Literal["A", "B"]
    why: str
