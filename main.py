import os
import hashlib
import json
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, Request, Response, status, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from sqlalchemy import func
from sqlalchemy.orm import Session

import models
import schemas
from database import engine, get_db

models.Base.metadata.create_all(bind=engine)   # creates the table if missing

# ---------- API key (401) ----------
API_KEY = os.getenv("API_KEY", "my-secret-key-123")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_api_key(key: str = Depends(api_key_header)):
    if key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


# ---------- Rate limiting (429) ----------
RATE_LIMIT = 30          # requests allowed ...
WINDOW_SECONDS = 60     # ... per this many seconds
request_log = defaultdict(deque)


def rate_limiter(request: Request):
    client = request.client.host if request.client else "unknown"
    now = time.time()
    log = request_log[client]
    while log and now - log[0] > WINDOW_SECONDS:
        log.popleft()                       # forget old requests
    if len(log) >= RATE_LIMIT:
        raise HTTPException(status_code=429,
                            detail="Too many requests. Please try again later.")
    log.append(now)


app = FastAPI(title="Expense Manager REST API", version="1.0",
              dependencies=[Depends(rate_limiter), Depends(verify_api_key)])

# ---------- CORS ----------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],       # websites allowed to call this API
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count", "Location"],  # headers the browser may read
)


@app.get("/")
def home():
    return {"message": "Expense Manager REST API is running"}


# CREATE -> POST -> 201 Created
@app.post("/api/v1/expenses", response_model=schemas.ExpenseOut,
          status_code=status.HTTP_201_CREATED)
def create_expense(expense: schemas.ExpenseCreate, response: Response,
                   db: Session = Depends(get_db)):
    new_expense = models.Expense(**expense.model_dump())
    db.add(new_expense)
    db.commit()
    db.refresh(new_expense)
    response.headers["Location"] = f"/api/v1/expenses/{new_expense.id}"
    return new_expense


# READ ALL -> GET -> filter, sort, paginate
@app.get("/api/v1/expenses", response_model=list[schemas.ExpenseOut])
def list_expenses(
    response: Response,
    category: Optional[str] = None,
    min_amount: Optional[float] = Query(None, gt=0),
    max_amount: Optional[float] = Query(None, gt=0),
    sort: str = Query("date", pattern="^(date|amount|title)$"),
    order: str = Query("asc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(models.Expense)

    # filtering
    if category:
        query = query.filter(func.lower(models.Expense.category) == category.lower())
    if min_amount is not None:
        query = query.filter(models.Expense.amount >= min_amount)
    if max_amount is not None:
        query = query.filter(models.Expense.amount <= max_amount)

    total = query.count()

    # sorting
    column = getattr(models.Expense, sort)
    query = query.order_by(column.desc() if order == "desc" else column.asc())

    # pagination
    items = query.offset((page - 1) * limit).limit(limit).all()

    response.headers["X-Total-Count"] = str(total)
    return items


# SUMMARY -> total spent per category
# (placed before /{expense_id} routes so the URL is never confused with an id)
@app.get("/api/v1/summary")
def summary(db: Session = Depends(get_db)):
    rows = (db.query(models.Expense.category, func.sum(models.Expense.amount))
              .group_by(models.Expense.category).all())
    by_category = {cat: round(total, 2) for cat, total in rows}
    return {"by_category": by_category, "total": round(sum(by_category.values()), 2)}


# READ ONE -> GET -> 200, 304 or 404 (with ETag caching)
@app.get("/api/v1/expenses/{expense_id}", response_model=schemas.ExpenseOut)
def get_expense(expense_id: int, request: Request, response: Response,
                db: Session = Depends(get_db)):
    expense = db.get(models.Expense, expense_id)
    if expense is None:
        raise HTTPException(status_code=404, detail="Expense not found")

    # fingerprint of the current data
    data = schemas.ExpenseOut.model_validate(expense).model_dump(mode="json")
    tag = hashlib.md5(json.dumps(data, sort_keys=True).encode()).hexdigest()

    # if the client already has this version, say "Not Modified"
    client_tag = request.headers.get("if-none-match", "").replace("W/", "").strip('"')
    if client_tag == tag:
        return Response(status_code=304, headers={"ETag": f'"{tag}"'})

    response.headers["ETag"] = f'"{tag}"'
    response.headers["Cache-Control"] = "max-age=60"
    return expense


# REPLACE -> PUT -> 200 or 404 (all fields required)
@app.put("/api/v1/expenses/{expense_id}", response_model=schemas.ExpenseOut)
def replace_expense(expense_id: int, data: schemas.ExpenseCreate,
                    db: Session = Depends(get_db)):
    expense = db.get(models.Expense, expense_id)
    if expense is None:
        raise HTTPException(status_code=404, detail="Expense not found")
    for field, value in data.model_dump().items():
        setattr(expense, field, value)
    db.commit()
    db.refresh(expense)
    return expense


# PARTIAL UPDATE -> PATCH -> 200 or 404 (only sent fields change)
@app.patch("/api/v1/expenses/{expense_id}", response_model=schemas.ExpenseOut)
def update_expense(expense_id: int, data: schemas.ExpensePatch,
                   db: Session = Depends(get_db)):
    expense = db.get(models.Expense, expense_id)
    if expense is None:
        raise HTTPException(status_code=404, detail="Expense not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(expense, field, value)
    db.commit()
    db.refresh(expense)
    return expense


# DELETE -> 204 No Content or 404
@app.delete("/api/v1/expenses/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(expense_id: int, db: Session = Depends(get_db)):
    expense = db.get(models.Expense, expense_id)
    if expense is None:
        raise HTTPException(status_code=404, detail="Expense not found")
    db.delete(expense)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)