from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.datastructures import UploadFile as FormFile

from planning_validator import database
from planning_validator.schemas import Check, CheckCreated
from planning_validator.tasks import submit_check

HERE = Path(__file__).parent
templates = Jinja2Templates(directory=HERE / "templates")


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="Conservation area checker", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
# The GOV.UK stylesheet loads its fonts and images from /assets
app.mount("/assets", StaticFiles(directory=HERE / "static/govuk/assets"), name="assets")


# ---------- API: JSON for machine clients ----------


@app.post("/checks", status_code=202)
async def create_check(file: UploadFile, background_tasks: BackgroundTasks, response: Response) -> CheckCreated:
    content = await file.read()
    check = submit_check(content, background_tasks)
    response.headers["Location"] = f"/checks/{check.id}"
    return CheckCreated(id=check.id, status=check.status)


@app.get("/checks/{check_id}")
def read_check(check_id: str) -> Check:
    check = database.get_check(check_id)
    if check is None:
        raise HTTPException(status_code=404, detail="Check not found")
    return check


# ---------- Web pages: HTML for people  ----------


@app.get("/", response_class=HTMLResponse)
def upload_page(request: Request):
    return templates.TemplateResponse(request, "upload.html")


@app.post("/upload")
async def upload_form(request: Request, background_tasks: BackgroundTasks):
    form = await request.form()
    file = form.get("file")
    # A browser still sends the field, with an empty filename, when no file is chosen
    if not isinstance(file, FormFile) or not file.filename:
        return templates.TemplateResponse(request, "upload.html", {"error": "Select a CSV file"}, status_code=400)
    check = submit_check(await file.read(), background_tasks)
    return RedirectResponse(f"/results/{check.id}", status_code=303)


@app.get("/results/{check_id}", response_class=HTMLResponse)
def results_page(request: Request, check_id: str):
    check = database.get_check(check_id)
    if check is None:
        raise HTTPException(status_code=404, detail="Check not found")
    return templates.TemplateResponse(request, "results.html", {"check": check})
