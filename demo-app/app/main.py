from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse


def user(authorization: str | None = Header(None)):
    if authorization != "Bearer demo-token":
        raise HTTPException(401)


app = FastAPI()
account = APIRouter(prefix="/account", dependencies=[Depends(user)])


@app.middleware("http")
async def guard_internal(request: Request, call_next):
    if request.url.path.startswith("/internal") and "authorization" not in request.headers:
        return JSONResponse({}, status_code=401)
    return await call_next(request)


@app.get("/profile", dependencies=[Depends(user)])
def profile():
    return {"email": "demo@example.com"}


@account.get("/orders/{order_id}")
def order(order_id: int):
    return {"order": order_id}


@app.get("/internal/stats")
def stats():
    return {"orders": 3}


@app.post("/notes", dependencies=[Depends(user)])
def create_note():
    return {"created": True}


@app.delete("/notes/{note_id}", dependencies=[Depends(user)])
def delete_note(note_id: int):
    return {"deleted": note_id}


app.include_router(account)
