import io
import os
import secrets
from concurrent.futures import ThreadPoolExecutor

from . import STUDIO_HOST, STUDIO_PORT

from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from .core import (
    FORMATS,
    HOME,
    Path,
    get,
    ingest,
    json,
    pack,
    read,
    save,
    shutil,
    story,
    tempfile,
    uuid,
)
from .golden import seed
from .semantic import tag

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
pool = ThreadPoolExecutor(1)
jobs = {}
token = secrets.token_urlsafe(24)


def studio_bind() -> tuple[str, int]:
    port = int(os.environ.get("MOTIONLIB_STUDIO_PORT", STUDIO_PORT))
    return STUDIO_HOST, port


@app.middleware("http")
async def guard(req: Request, call_next):
    host = req.headers.get("host", "")
    bind_host, bind_port = studio_bind()
    if (
        host != f"{bind_host}:{bind_port}"
        or req.headers.get("sec-fetch-site", "same-origin")
        not in ("same-origin", "none")
        or (req.method != "GET" and req.headers.get("x-motion") != token)
    ):
        return Response(status_code=403)
    if req.method == "POST" and (
        not req.headers.get("content-length", "").isdigit()
        or int(req.headers["content-length"]) > 257 * 1024**2
    ):
        return Response(status_code=413)
    try:
        r = await call_next(req)
    except Exception as e:
        return JSONResponse({"detail": str(e)}, 400)
    r.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
        }
    )
    return r


@app.get("/")
def index():
    return HTMLResponse(
        Path(__file__)
        .with_name("index.html")
        .read_text(encoding="utf8")
        .replace("__TOKEN__", token)
    )


@app.get("/items")
def items(
    q: str = "",
    field: str = "all",
    limit: int = 5000,
    tags: str = "",
    motion_kind: str = "",
    imported_since: str = "",
    imported_until: str = "",
    quality_status: str = "",
    body_region: str = "",
):
    from .studio_items import list_items

    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else None
    payload = list_items(
        q,
        field,
        limit=min(max(limit, 1), 10000),
        filter_tags=tag_list,
        motion_kind=motion_kind,
        imported_since=imported_since,
        imported_until=imported_until,
        quality_status=quality_status,
        body_region=body_region,
    )
    return JSONResponse(
        payload,
        headers={"X-Motion-Dedupe-Visible": str(len(payload))},
    )


@app.get("/items/search-fields")
def items_search_fields():
    from .studio_items import SEARCH_FIELDS

    return SEARCH_FIELDS


@app.get("/items/filter-options")
def items_filter_options():
    from .studio_items import filter_options

    return filter_options()


@app.get("/items/{key}")
def item_detail(key: str):
    from .studio_items import get_item_row

    return get_item_row(key, full=True)


def job(func):
    key = uuid.uuid4().hex
    state = jobs[key] = dict(progress=0, status="running")

    def work():
        try:
            result = func(lambda n: state.update(progress=n))
            state.update(status="done", progress=1, item=result)
        except Exception as e:
            state.update(status="error", detail=str(e))

    pool.submit(work)
    return key


@app.get("/jobs/{key}")
def status(key: str):
    return jobs[key]


@app.post("/multiview")
def multicam(file: UploadFile, ids: str = Form(...)):
    from .multiview import reconstruct

    if not file.size or file.size > 2_000_000:
        raise ValueError("Kalibrierdatei ungültig")
    with tempfile.NamedTemporaryFile(suffix=".qca", delete=False) as t:
        shutil.copyfileobj(file.file, t)

    def run(_):
        try:
            return reconstruct(t.name, ids.split())
        finally:
            Path(t.name).unlink(missing_ok=True)

    return job(run)


@app.post("/demo")
def demo():
    return job(lambda _: seed())


@app.post("/upload")
def upload(file: UploadFile, options: str = Form("{}")):
    ext = Path(file.filename).suffix.lower()
    if ext not in FORMATS:
        raise ValueError("Unbekanntes Format")
    opt = json.loads(options)
    opt["title"] = Path(file.filename).stem[:100]
    HOME.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=HOME, suffix=ext, delete=False) as t:
        shutil.copyfileobj(file.file, t)

    def run(cb):
        try:
            if opt.get("people"):
                from .people import people

                return people(Path(t.name), int(opt["people"]), opt["title"])[0]
            return ingest(Path(t.name), opt, cb)
        finally:
            Path(t.name).unlink(missing_ok=True)

    return job(run)


@app.get("/items/{key}/{name}")
def file(key: str, name: str):
    path = get(key)
    if name in ("preview.jpg", "poster.jpg"):
        from .studio_items import ensure_preview_poster

        return FileResponse(
            ensure_preview_poster(path),
            media_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=86400"},
        )
    if name == "preview.mp4":
        mp4 = path / "preview.mp4"
        if mp4.is_file():
            return FileResponse(
                mp4,
                media_type="video/mp4",
                headers={"Cache-Control": "public, max-age=86400"},
            )
    if name == "points":
        from .rig import P, fk, np

        a = read(path / "motion.json")
        return dict(
            points=fk(np.array(a["root"]), np.array(a["rotations"])).round(5).tolist(),
            parents=P,
        )
    if name == "package.zip":
        out = io.BytesIO()
        pack(key, out)
        return Response(out.getvalue(), media_type="application/zip")
    if name not in read(path / "manifest.json")["files"] or Path(name).name != name:
        raise ValueError("Datei fehlt")
    return FileResponse(path / name)


@app.post("/items/{key}/edit")
def edit(key: str, data: dict):
    p = get(key) / "manifest.json"
    m = read(p)
    m.update(
        title=str(data["title"]).strip()[:100] or key,
        tags=[x.strip()[:60] for x in data["tags"].split(",") if x.strip()][:40],
    )
    save(p, m)
    return m


@app.post("/items/{key}/vision")
def vision(key: str, remote: bool = False):
    return job(lambda _: tag(get(key), remote))


@app.post("/items/{key}/story")
def bridge(key: str, data: dict):
    return story(key, **data)


@app.post("/items/{key}/community")
def community(key: str, data: dict):
    if data.get("rights") is not True or not data.get("license"):
        raise ValueError("Rechte fehlen")
    out = io.BytesIO()
    pack(key, out, data["license"], data["credit"])
    return Response(out.getvalue(), media_type="application/zip")


@app.post("/items/{key}/delete")
def delete(key: str):
    shutil.rmtree(get(key))
    return True
