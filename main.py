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

load_dotenv()

Base.metadata.create_all(bind=engine)

app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key=os.environ["SECRET_KEY"])
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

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
    return templates.TemplateResponse(request=request, name="register.html")


@app.post("/register")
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

    request.session["user_id"] = user.id
    return RedirectResponse("/", status_code=303)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")


@app.post("/login")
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

    request.session["user_id"] = user.id
    return RedirectResponse("/", status_code=303)


@app.get("/logout")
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