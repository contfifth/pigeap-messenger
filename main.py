from db.database import Base, engine, get_db
from db.models import User
import os
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Form, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware
from urllib.parse import quote
from urllib.parse import quote
from sqlalchemy import select, func, or_, and_, update
from sqlalchemy.orm import Session, selectinload
from db.models import User, Message
from urllib.parse import quote, urlparse
from fastapi import WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool
from db.database import Base, engine, get_db, SessionLocal
import secrets
import time

load_dotenv()

Base.metadata.create_all(bind=engine)

app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key=os.environ["SECRET_KEY"])
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ["SECRET_KEY"],
    same_site="lax",
    https_only=os.environ.get("HTTPS_ONLY") == "1",
)


def get_csrf_token(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


templates.env.globals["csrf_token"] = get_csrf_token


def verify_csrf(request: Request, csrf_token: str = Form(default="")):
    expected = request.session.get("csrf_token")
    if not expected or not secrets.compare_digest(csrf_token.encode(), expected.encode()):
        raise HTTPException(
            status_code=403,
            detail="Ошибка проверки формы. Обновите страницу и попробуйте снова.",
        )


password_hash = PasswordHash.recommended()


@app.get('/', response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    user_id = request.session.get("user_id")
    if user_id is None:
        return None
    return db.get(User, user_id)


def require_user(user: User | None = Depends(get_current_user)) -> User:
    if user is None:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    request.session["reg_ts"] = time.time()
    return templates.TemplateResponse(request=request, name="register.html")


@app.post("/register", dependencies=[Depends(verify_csrf)])
def register(
        request: Request,
        username: str = Form(),
        email: str = Form(),
        password: str = Form(),
        password2: str = Form(),
        db: Session = Depends(get_db),
):
    username = username.strip()
    email = email.strip().lower()

    errors = []
    if len(username) < 3:
        errors.append("Имя должно быть не короче 3 символов")
    if "@" not in email or "." not in email:
        errors.append("Введите корректный email")
    if len(password) < 8:
        errors.append("Пароль должен быть не короче 8 символов")
    if password != password2:
        errors.append("Пароли не совпадают")

    if not errors:
        taken = db.scalar(
            select(User).where((User.email == email) | (User.username == username))
        )
        if taken:
            errors.append("Пользователь с таким email или именем уже есть")

    if errors:
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"errors": errors, "username": username, "email": email},
            status_code=400,
        )

    user = User(username=username, email=email, password_hash=password_hash.hash(password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"errors": ["Пользователь с таким email или именем уже есть"],
                     "username": username, "email": email},
            status_code=400,
        )
    request.session.clear()

    request.session["user_id"] = user.id
    return RedirectResponse("/", status_code=303)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")


@app.post("/login", dependencies=[Depends(verify_csrf)])
def login(
        request: Request,
        email: str = Form(),
        password: str = Form(),
        db: Session = Depends(get_db),
):
    email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))

    if not user or not password_hash.verify(password, user.password_hash):
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Неверный email или пароль", "email": email},
            status_code=401,
        )

    request.session.clear()

    request.session["user_id"] = user.id
    return RedirectResponse("/", status_code=303)


@app.post("/logout", dependencies=[Depends(verify_csrf)])
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)


@app.get("/profile", response_class=HTMLResponse)
def profile(request: Request, user: User = Depends(require_user)):
    return templates.TemplateResponse(
        request=request,
        name="profile.html",
        context={"user": user},
    )


@app.get("/search_user", response_class=HTMLResponse)
def page_user(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="search_user.html",
    )


@app.get("/search", response_class=HTMLResponse)
def search(q: str = ""):
    q = q.strip()
    if not q:
        return RedirectResponse("/", status_code=303)
    # отдаем в user_search текст введеный в поле поиска
    return RedirectResponse(f"/users/{quote(q)}", status_code=303)


@app.get("/users/{username}", response_class=HTMLResponse)
def user_search(request: Request, username: str, db: Session = Depends(get_db)):
    found = db.scalar(select(User).where(User.username == username))
    return templates.TemplateResponse(
        request=request,
        name="search_user.html",
        context={"found": found, "username": username},
        status_code=200 if found else 404,
    )


@app.get("/companion", response_class=HTMLResponse)
def another_user(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="another_user.html",
    )


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.username) == username.lower()))


@app.get("/chat/{username}", response_class=HTMLResponse)
def chat(request: Request, username: str,
         me: User = Depends(require_user), db: Session = Depends(get_db)):
    other = get_user_by_username(db, username)
    if other is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    messages = list(reversed(db.scalars(
        select(Message)
        .where(or_(
            and_(Message.sender_id == me.id, Message.recipient_id == other.id),
            and_(Message.sender_id == other.id, Message.recipient_id == me.id),
        ))
        .order_by(Message.id.desc())
        .limit(100)
    ).all()))

    db.execute(
        update(Message)
        .where(Message.sender_id == other.id,
               Message.recipient_id == me.id,
               Message.is_read.is_(False))
        .values(is_read=True)
    )
    db.commit()

    return templates.TemplateResponse(
        request=request, name="chat.html",
        context={"me": me, "other": other, "messages": messages},
    )


@app.post("/chat/{username}", dependencies=[Depends(verify_csrf)])
def send_message(username: str, text: str = Form(),
                 me: User = Depends(require_user), db: Session = Depends(get_db)):
    other = get_user_by_username(db, username)
    if other is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    text = text.strip()
    if text and len(text) <= 2000:
        db.add(Message(sender_id=me.id, recipient_id=other.id, text=text))
        db.commit()

    return RedirectResponse(f"/chat/{quote(other.username)}", status_code=303)


@app.get("/messages", response_class=HTMLResponse)
def inbox(request: Request, me: User = Depends(require_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Message)
        .where(or_(Message.sender_id == me.id, Message.recipient_id == me.id))
        .options(selectinload(Message.sender), selectinload(Message.recipient))
        .order_by(Message.id.desc())
        .limit(500)
    ).all()

    dialogs = {}
    for m in rows:
        other = m.recipient if m.sender_id == me.id else m.sender
        if other.id not in dialogs:
            dialogs[other.id] = {"user": other, "last": m}

    return templates.TemplateResponse(
        request=request, name="inbox.html",
        context={"me": me, "dialogs": list(dialogs.values())},
    )


class ConnectionManager:
    def __init__(self):
        self.active: dict[int, set[WebSocket]] = {}

    async def connect(self, user_id: int, ws: WebSocket):
        await ws.accept()
        self.active.setdefault(user_id, set()).add(ws)

    def disconnect(self, user_id: int, ws: WebSocket):
        conns = self.active.get(user_id)
        if conns:
            conns.discard(ws)
            if not conns:
                del self.active[user_id]

    async def send_to_user(self, user_id: int, data: dict):
        for ws in list(self.active.get(user_id, ())):
            try:
                await ws.send_json(data)
            except Exception:
                self.disconnect(user_id, ws)


manager = ConnectionManager()


def save_message(sender_id: int, to_username: str, text: str) -> dict | None:
    with SessionLocal() as db:
        recipient = get_user_by_username(db, to_username)
        if recipient is None:
            return None
        msg = Message(sender_id=sender_id, recipient_id=recipient.id, text=text)
        db.add(msg)
        db.commit()
        db.refresh(msg)
        sender = db.get(User, sender_id)
        return {
            "id": msg.id,
            "sender_id": sender_id,
            "sender": sender.username,
            "recipient_id": recipient.id,
            "recipient": recipient.username,
            "text": msg.text,
            "time": msg.created_at.strftime("%d.%m %H:%M"),
        }


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    # защита: принимаем соединения только с нашего же сайта
    origin = ws.headers.get("origin")
    if origin and urlparse(origin).netloc != ws.headers.get("host"):
        await ws.close(code=1008)
        return

    # кто подключился: берём из сессии, как и в обычных маршрутах
    user_id = ws.session.get("user_id")
    if user_id is None:
        await ws.close(code=1008)
        return

    await manager.connect(user_id, ws)
    try:
        while True:
            data = await ws.receive_json()
            to = str(data.get("to") or "").strip()
            text = str(data.get("text") or "").strip()
            if not text or len(text) > 2000:
                continue

            msg = await run_in_threadpool(save_message, user_id, to, text)
            if msg is None:
                continue

            await manager.send_to_user(msg["recipient_id"], msg)
            if msg["recipient_id"] != user_id:
                await manager.send_to_user(user_id, msg)
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(user_id, ws)
