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
from .tools import Toolbox

STATIC = Path(__file__).parent / "static"
DEMO_PASSWORD = "demo-only"  # Made-up data only. See "What a real launch would still need" in the README.
REMEMBER = 10  # Messages kept per chat
MAX_CHATS = 500
log = logging.getLogger("standsense")


class Login(BaseModel):
    club: str = Field(max_length=40)
    password: str = Field(max_length=100)


class Question(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class Decision(BaseModel):
    decision: Literal["approved", "rejected"]


def create_app(store=None, brain=None):
    store, brain = store or Store(), brain or brains.choose()
    chats: OrderedDict[str, list[dict]] = OrderedDict()
    app = FastAPI(title="StandSense", docs_url=None, redoc_url=None, openapi_url=None)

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
        return {"overview": store.overview(club), "profiles": [box.buyer_profile(p) for p in profiles.PRODUCTS],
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
        return store.draft(club, draft_id)

    @app.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
