"""ChallengeDesk HTTP API (FastAPI).

Participant endpoints : /api/questions, /api/participant/questions
Support endpoints     : /api/support/...  (need header X-Support-Token)

Auth here is demo-level on purpose (a shared support token; participants are
identified by email). A real deployment would use SSO -- see README "Limits".
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field

from . import workflow
from .agents.spec import load_specs
from .config import settings
from .db import connect, init_db, row_to_dict
from .insights import daily_digest
from .knowledge.retriever import rebuild_index
from .lifecycle import TRANSITIONS
from .llm.providers import get_llm
from .tools.registry import ensure_registered
from .tools.tickets import list_tickets


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    ensure_registered()
    yield


app = FastAPI(title="ChallengeDesk", version="1.0.0", lifespan=lifespan)


class QuestionIn(BaseModel):
    email: EmailStr
    subject: str = Field(min_length=3, max_length=150)
    message: str = Field(min_length=5, max_length=4000)


class ApproveIn(BaseModel):
    reviewer: str = Field(default="support", max_length=60)
    reply: str | None = Field(default=None, max_length=4000)


class RejectIn(BaseModel):
    reviewer: str = Field(default="support", max_length=60)
    reason: str = Field(min_length=3, max_length=500)


class ReplyIn(BaseModel):
    reviewer: str = Field(default="support", max_length=60)
    body: str = Field(min_length=3, max_length=4000)


class CloseIn(BaseModel):
    reviewer: str = Field(default="support", max_length=60)


def require_support(x_support_token: str = Header(default="")) -> None:
    if x_support_token != settings.support_token:
        raise HTTPException(status_code=401, detail="support token required")


def _wf(fn, *args):
    try:
        return fn(*args)
    except workflow.WorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except workflow.IllegalTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail="not found")


# ---------------------------------------------------------------- public
@app.get("/api/health")
def health():
    llm = get_llm()
    return {"ok": True, "llm_provider": llm.name, "llm_model": llm.model,
            "retrieval_min_score": settings.retrieval_min_score}


@app.post("/api/questions", status_code=201)
def submit(q: QuestionIn):
    result = workflow.submit_question(q.email, q.subject, q.message)
    return {"id": result["id"], "status": "received",
            "message": "Thanks! A support team member will review the answer before it's posted here."}


@app.get("/api/participant/questions")
def my_questions(email: EmailStr):
    return workflow.participant_questions(email)


# ---------------------------------------------------------------- support
support = [Depends(require_support)]


@app.get("/api/support/questions", dependencies=support)
def support_list(state: str | None = None):
    return workflow.list_questions(state)


@app.get("/api/support/questions/{qid}", dependencies=support)
def support_detail(qid: str):
    q = workflow.get_question(qid)
    if q is None:
        raise HTTPException(status_code=404, detail="not found")
    return q


@app.post("/api/support/questions/{qid}/approve", dependencies=support)
def support_approve(qid: str, body: ApproveIn):
    return _wf(workflow.approve, qid, body.reviewer, body.reply)


@app.post("/api/support/questions/{qid}/reject", dependencies=support)
def support_reject(qid: str, body: RejectIn):
    return _wf(workflow.reject, qid, body.reviewer, body.reason)


@app.post("/api/support/questions/{qid}/reply", dependencies=support)
def support_reply(qid: str, body: ReplyIn):
    return _wf(workflow.human_reply, qid, body.reviewer, body.body)


@app.get("/api/support/tickets", dependencies=support)
def support_tickets():
    return list_tickets()


@app.post("/api/support/tickets/{tid}/close", dependencies=support)
def support_close(tid: str, body: CloseIn):
    return _wf(workflow.close_ticket_and_resolve, tid, body.reviewer)


@app.get("/api/support/insights", dependencies=support)
def support_insights():
    return daily_digest()


@app.get("/api/support/participants", dependencies=support)
def support_participants():
    with connect() as conn:
        return [row_to_dict(r) for r in conn.execute("SELECT * FROM participants ORDER BY team")]


@app.get("/api/support/agents", dependencies=support)
def support_agents():
    return {"agents": [vars(s) for s in load_specs().values()],
            "lifecycle": {k: sorted(v) for k, v in TRANSITIONS.items()}}


@app.post("/api/support/reindex", dependencies=support)
def support_reindex():
    return {"chunks": rebuild_index()}


# ---------------------------------------------------------------- frontend
_dist = Path(settings.frontend_dist)
if (_dist / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        return FileResponse(_dist / "index.html")
