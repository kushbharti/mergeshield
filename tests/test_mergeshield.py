import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
HEADER = """from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

def auth(authorization: str | None = Header(None)):
    if authorization != "Bearer t":
        raise HTTPException(401)

def forbid():
    raise HTTPException(403)

def noop():
    pass
"""


def app(deps="[Depends(auth)]", method="get", app_args="", extra="", body="return 1",
        path="/p", route_args="", params=""):
    return (f"{HEADER}\napp = FastAPI({app_args})\n{extra}\n"
            f"@app.{method}('{path}', dependencies={deps}{route_args})\n"
            f"def p({params}):\n    {body}\n")


ROUTER = HEADER + """
app = FastAPI()
r = APIRouter(dependencies=[Depends(auth)])
@r.get('/p')
def p():
    return 1
app.include_router(r)
"""
MIDDLEWARE = app("[]", extra="""@app.middleware('http')
async def m(request: Request, nxt):
    return JSONResponse({}, 401)
""")
AUTH = "AUTHENTICATION BEHAVIOR REGRESSION"


def run(tmp_path, base, head, settings=None, head_settings=None, rev="HEAD"):
    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a],
                       cwd=tmp_path, check=True, capture_output=True)

    def write(source, cfg):
        (tmp_path / "app").mkdir(exist_ok=True)
        (tmp_path / "app/__init__.py").touch()
        (tmp_path / "app/main.py").write_text(source)
        if cfg is not None:
            (tmp_path / ".chainguard/mergeshield/settings.json").write_text(cfg)

    shutil.copytree(ROOT / ".chainguard", tmp_path / ".chainguard")
    (tmp_path / ".chainguard/mergeshield/settings.json").unlink()
    write(base, settings)
    git("init", "-q")
    git("add", "-A")
    git("commit", "-qm", "base")
    write(head, head_settings)
    out = tmp_path / "report.json"
    p = subprocess.run([sys.executable, ".chainguard/mergeshield/scan.py", "--base", rev,
                        "--json", str(out)], check=False, cwd=tmp_path, capture_output=True, text=True,
                       env={**os.environ, "CHAINGUARD_BASE_REVISION": ""})
    return p.returncode, json.loads(out.read_text())


CASES = {
    "unchanged": (app(), app(), 0, "PASS"),
    "403_kept": (app("[Depends(forbid)]"), app("[Depends(forbid)]"), 0, "PASS"),
    "removed_auth": (app(), app("[]"), 1, "FAILED"),
    "noop": (app(), app("[Depends(noop)]"), 1, "FAILED"),
    "to_404": (app(), app("[]", body="raise HTTPException(404)"), 1, "FAILED"),
    "to_422": (app(), app("[]", params="q: int"), 1, "FAILED"),
    "to_500": (app(), app("[]", body="raise RuntimeError()"), 1, "FAILED"),
    "to_router": (app(), ROUTER, 0, "PASS"),
    "to_app": (app(), app("[]", app_args="dependencies=[Depends(auth)]"), 0, "PASS"),
    "to_middleware": (app(), MIDDLEWARE, 0, "PASS"),
    "post": (app(method="post"), app("[]", method="post"), 1, "FAILED"),
    "delete": (app(method="delete"), app("[]", method="delete"), 1, "FAILED"),
    "path_param": (app(path="/p/{i}"), app("[]", path="/p/{i}"), 1, "FAILED"),
    "hidden": (app(), app("[]", route_args=", include_in_schema=False"), 1, "FAILED"),
    "route_gone": (app(), app(path="/other"), 0, "PASS"),
    "startup": (app(), "raise RuntimeError('boom')", 2, "SETUP ERROR"),
    "bad_dependency": (app(), "import not_a_real_package", 2, "SETUP ERROR"),
    "no_fastapi": ("x = 1", "x = 2", 0, "NOT APPLICABLE"),
}


@pytest.mark.parametrize("name", CASES)
def test_case(tmp_path, name):
    base, head, code, result = CASES[name]
    got_code, report = run(tmp_path, base, head)
    assert (got_code, report["result"]) == (code, result), report
    if code == 1:
        finding = report["findings"][0]
        assert finding["status"] == AUTH and finding["file"].endswith("main.py")
        assert finding["line"] > 0
    if name == "route_gone":
        assert report["findings"][0]["status"] == "ROUTE REMOVED"


@pytest.mark.parametrize("settings", ["{bad", '{"nope": 1}', '{"timeout": "1"}'])
def test_invalid_settings(tmp_path, settings):
    assert run(tmp_path, app(), app(), settings=settings)[0] == 2


def test_base_settings_win(tmp_path):
    code, _ = run(tmp_path, app(), app("[]"), settings="{}",
                  head_settings='{"exclude": ["GET /p"]}')
    assert code == 1


def test_excluded_is_reported(tmp_path):
    _, report = run(tmp_path, app(), app("[]"), settings='{"exclude": ["GET /p"]}')
    assert "GET /p (excluded)" in report["not_tested"]


def test_timeout(tmp_path):
    slow = app() + "import time\ntime.sleep(20)\n"
    assert run(tmp_path, app(), slow, settings='{"timeout": 8}')[0] == 2


def test_invalid_revision(tmp_path):
    assert run(tmp_path, app(), app(), rev="nope")[0] == 2


def test_mount_is_not_tested(tmp_path):
    source = app() + "app.mount('/sub', FastAPI())\n"
    _, report = run(tmp_path, source, source)
    assert report["result"] == "PASS (PARTIAL)"


def test_malformed_worker_output(tmp_path):
    head = app() + "import atexit, sys\natexit.register(lambda: open(sys.argv[2],'w').write('x'))\n"
    assert run(tmp_path, app(), head)[0] == 2
