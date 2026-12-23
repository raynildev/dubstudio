"""Loopback-only, single-user API. No static storage mount."""
import asyncio
import hashlib
from threading import Lock
from typing import Annotated, Literal
from urllib.parse import unquote

from fastapi import APIRouter, Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from packages.engine import media
from packages.engine.providers import LocalCPU, provider
from packages.engine.repository import Repository, conflict
from packages.engine.storage import CHUNK, Problem, Settings, io_error, writer

from .models import Artifact, Create, Identifier, Job, JobDetail, MediaAsset, Project, Queue

router = APIRouter(prefix="/api")
init_lock = Lock()


def database(request: Request):
    with init_lock:
        if not hasattr(request.app.state, "repo"):
            request.app.state.repo = Repository(Settings.load())
        return request.app.state.repo


DB = Annotated[Repository, Depends(database)]


def failure(exc):
    return JSONResponse({"code": exc.code, "message": exc.message}, status_code=exc.status)


def install(app: FastAPI):
    app.include_router(router)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        return failure(Problem("INVALID_REQUEST", "Check identifiers and input fields."))

    @app.exception_handler(Problem)
    async def problem(request, exc):
        return failure(exc)

    @app.exception_handler(OSError)
    async def storage_error(request, exc):
        return failure(io_error(exc))

    @app.middleware("http")
    async def local_only(request, call_next):
        if request.url.path.startswith("/api/") and request.url.path != "/api/system":
            local = {"127.0.0.1", "::1", "localhost", "testclient"}
            host = request.headers.get("host", "")
            origin = request.headers.get("origin")
            if (not request.client or request.client.host not in local or request.url.hostname not in local
                    or (origin and origin != "http://" + host)
                    or request.headers.get("sec-fetch-site") == "cross-site"):
                return failure(Problem("LOCAL_ONLY", "Open this workspace locally.", 403))
            if request.method == "POST" and request.headers.get("x-dubstudio") != "1":
                return failure(Problem("HEADER", "Missing local request header.", 403))
            if request.method == "POST" and not request.url.path.endswith("/media"):
                length = request.headers.get("content-length", "")
                if not length.isdecimal() or len(length) > 5 or int(length) > 4096:
                    return failure(Problem("BODY_LIMIT", "Expected a small request body.", 413))
        try:
            response = await call_next(request)
        except Exception:
            return failure(Problem("INTERNAL", "Unexpected local processing error.", 500))
        response.headers["Cache-Control"] = "no-store"
        return response


@router.post("/projects", status_code=201)
def create(payload: Create, db: DB) -> Project:
    return db.create(payload.name)


@router.get("/projects")
def projects(db: DB) -> list[Project]:
    return db.projects()


@router.get("/projects/{pid}")
def project(pid: Identifier, db: DB) -> Project:
    return db.project(pid)


@router.get("/projects/{pid}/media")
def source(pid: Identifier, db: DB) -> MediaAsset:
    return db.source(pid)


@router.post("/projects/{pid}/media", status_code=201, openapi_extra={
    "requestBody": {"required": True, "content": {"application/octet-stream": {
        "schema": {"type": "string", "format": "binary"}}}}
})
async def upload(pid: Identifier, request: Request, db: DB,
                 x_filename: Annotated[str, Header(max_length=1024)]) -> MediaAsset:
    cfg = db.cfg
    if request.headers.get("content-type") != "application/octet-stream":
        raise Problem("CONTENT_TYPE", "Send one binary media stream.", 415)
    ext = media.suffix(unquote(x_filename))
    length = request.headers.get("content-length")
    if length is not None and (len(length) > 18 or not length.isdecimal()):
        raise Problem("LENGTH", "Invalid upload length.", 400)
    expected = int(length) if length else None
    too_big = Problem("TOO_LARGE", "Upload exceeds the configured size limit.", 413)
    if expected and expected > cfg.upload_bytes:
        raise too_big
    if (await run_in_threadpool(db.project, pid))["status"] != "EMPTY":
        raise conflict()
    cfg.free(expected or 1)
    size, digest = 0, hashlib.sha256()
    with cfg.upload_slot(pid) as path:
        try:
            async with asyncio.timeout(cfg.timeout):
                with writer(path) as target:
                    async for chunk in request.stream():
                        size += len(chunk)
                        if size > cfg.upload_bytes:
                            raise too_big
                        for offset in range(0, len(chunk), CHUNK):
                            block = memoryview(chunk)[offset:offset + CHUNK]
                            cfg.free(len(block))
                            await run_in_threadpool(target.write, block)
                            digest.update(block)
        except (TimeoutError, ClientDisconnect):
            raise Problem("INCOMPLETE", "Upload interrupted.", 408) from None
        if not size or (expected is not None and size != expected):
            raise Problem("INCOMPLETE", "Empty or incomplete upload.", 400)
        meta = await run_in_threadpool(media.probe, cfg, path, ext)
        return await run_in_threadpool(db.attach, pid, path, ext, size, digest.hexdigest(), meta)


@router.post("/projects/{pid}/jobs", status_code=202)
def submit(pid: Identifier, db: DB,
           backend: Literal["local_cpu", "local_gpu", "remote_gpu"] = "local_cpu") -> JobDetail:
    return provider(db, backend).submit(pid)


@router.get("/jobs")
def jobs(db: DB, project_id: Identifier | None = None) -> list[Job]:
    return db.jobs(project_id)


@router.get("/jobs/{jid}")
def job(jid: Identifier, db: DB) -> JobDetail:
    return LocalCPU(db).status(jid)


@router.post("/jobs/{jid}/cancel")
def cancel(jid: Identifier, db: DB) -> JobDetail:
    return LocalCPU(db).cancel(jid)


@router.post("/jobs/{jid}/retry", status_code=202)
def retry(jid: Identifier, db: DB) -> JobDetail:
    return db.command(jid, "retry")


@router.get("/projects/{pid}/artifacts/{key}")
def artifact(pid: Identifier, key: Identifier, db: DB) -> Artifact:
    return LocalCPU(db).artifact(pid, key)


@router.get("/queue")
def queue(db: DB) -> Queue:
    return dict(db.queue(), upload_bytes=db.cfg.upload_bytes)
