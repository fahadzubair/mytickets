"""The web app: sign in, see the profiles, chat, and approve drafts."""
import logging
import secrets
from collections import OrderedDict
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

from . import agents, brains, profiles
from .store import Store
from .tools import Toolbox, ToolError, check_words, offer_warning

STATIC = Path(__file__).parent / "static"
DEMO_PASSWORD = "demo-only"  # Made-up data only. See "What a real launch would still need" in the README.
REMEMBER = 10  # Messages kept per chat
MAX_CHATS = 500
log = logging.getLogger("mytickets")


class Login(BaseModel):
    club: str = Field(max_length=40)
    password: str = Field(max_length=100)


class Question(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class Decision(BaseModel):
    decision: Literal["approved", "rejected"]


class Words(BaseModel):
    subject: str = Field(max_length=200)
    body: str = Field(max_length=2000)


def create_app(store=None, brain=None):
    store, brain = store or Store(), brain or brains.choose()
    chats: OrderedDict[str, list[dict]] = OrderedDict()
    app = FastAPI(title="MyTickets", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(SessionMiddleware, secret_key=secrets.token_hex(32), same_site="strict", max_age=8 * 3600)

    def signed_in(request: Request) -> str:
        club = request.session.get("club")
        if club not in store.clubs:
            raise HTTPException(401, "Please sign in")
        return club

    Club = Annotated[str, Depends(signed_in)]

    @app.post("/api/login")
    def login(form: Login, request: Request):
        right = secrets.compare_digest(form.password.encode(), DEMO_PASSWORD.encode())
        if form.club not in store.clubs or not right:
            raise HTTPException(401, "Wrong club or password")
        request.session.clear()
        request.session.update(club=form.club, chat=secrets.token_hex(16))
        return {"club": store.clubs[form.club]}

    @app.post("/api/logout")
    def logout(request: Request):
        chats.pop(request.session.get("chat"), None)
        request.session.clear()
        return {}

    @app.get("/api/dashboard")
    def dashboard(club: Club):
        box = Toolbox(store, club)
        return {"overview": store.overview(club), "profiles": [box.buyer_profile(p) for p in profiles.NAMES],
                "files": [vars(r) for r in store.reports[club]],
                "brain": "Claude" if isinstance(brain, brains.ClaudeBrain) else "scripted"}

    @app.post("/api/chat")
    def chat(question: Question, club: Club, request: Request):
        key, text = request.session["chat"], question.message.strip()
        if not text:
            raise HTTPException(422, "Please type a question")
        history, box = chats.get(key, []), Toolbox(store, club)
        try:
            reply, trail = agents.answer(brain, box, text, history)
        except agents.BrainError as e:
            log.warning("chat failed: %s", e)
            raise HTTPException(503, "The assistant is not available right now. Please try again.") from None
        chats[key] = [*history, {"role": "user", "content": text}, {"role": "assistant", "content": reply}][-REMEMBER:]
        chats.move_to_end(key)
        while len(chats) > MAX_CHATS:
            chats.popitem(last=False)
        return {"answer": reply, "trail": trail, "cards": box.cards}

    @app.post("/api/drafts/{draft_id}")
    def decide(draft_id: int, body: Decision, club: Club):
        if not store.draft(club, draft_id):
            raise HTTPException(404, "No such draft")
        if not store.decide(club, draft_id, body.decision):
            raise HTTPException(409, "This draft was already decided")
        return show(club, draft_id)

    def show(club, draft_id):
        draft = store.draft(club, draft_id)
        return {**draft, "warning": offer_warning(draft["subject"], draft["body"])}

    @app.get("/api/work")
    def work(club: Club):
        """Everything the Approvals, Leads and Replies screens show."""
        box = Toolbox(store, club)
        return {"drafts": [show(club, d["id"]) for d in store.drafts(club)], "lists": [box.show_list(i) for i in store.lists(club)],
                "replies": box.show_replies()}

    @app.put("/api/drafts/{draft_id}")
    def edit(draft_id: int, words: Words, club: Club):
        if not store.draft(club, draft_id):
            raise HTTPException(404, "No such draft")
        try:
            check_words(words.subject, words.body)
        except ToolError as e:
            raise HTTPException(422, str(e)) from None
        if not store.edit_draft(club, draft_id, words.subject.strip(), words.body.strip()):
            raise HTTPException(409, "Only a draft that is still waiting can be changed")
        return show(club, draft_id)

    @app.post("/api/drafts/{draft_id}/send")
    def send(draft_id: int, club: Club):
        if not store.draft(club, draft_id):
            raise HTTPException(404, "No such draft")
        sent = store.send(club, draft_id)
        if sent is None:
            raise HTTPException(409, "Only an approved draft can be sent, and only once")
        return {**show(club, draft_id), "sent": sent}

    @app.post("/api/replies/{reply_id}/answer")
    def answer_reply(reply_id: int, club: Club):
        try:
            return show(club, Toolbox(store, club).answer_reply(reply_id))
        except ToolError as e:
            raise HTTPException(409, str(e)) from None

    @app.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
