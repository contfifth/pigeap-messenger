from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


@app.get('/', response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")


"""@app.get('/cards', response_class=HTMLResponse)
def cards(request: Request):
    return templates.TemplateResponse(request=request, name="cards.html")"""


@app.get('/profile', response_class=HTMLResponse)
def profile(request: Request):
    return templates.TemplateResponse(request=request, name="profile.html")
