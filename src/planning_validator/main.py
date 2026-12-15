from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException, Response, UploadFile

from planning_validator import database
from planning_validator.schemas import Check, CheckCreated
from planning_validator.tasks import submit_check


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="Conservation area checker", lifespan=lifespan)


# ---------- API: JSON for machine clients ----------


@app.post("/checks", status_code=202)
async def create_check(
    file: UploadFile, background_tasks: BackgroundTasks, response: Response
) -> CheckCreated:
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
