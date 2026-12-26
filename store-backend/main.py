from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import os

from database import engine, Base, get_llm_db
from schema import Roles
from auth import require_role
from ml.llm_query import (
    classify_intent, execute_template, format_response,
    OUT_OF_SCOPE_MESSAGE, LLMQuotaExceededError, LLMUnavailableError
)
from routers import users, products, transactions


# Create tables
Base.metadata.create_all(bind=engine)


app = FastAPI()

# Comma-separated list of frontend addresses allowed to call the API
CORS_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]


app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"message": "PizzaStore API is operational", "docs": "/docs"}


# Resource routers — CRUD for users/auth, products, transactions/forecast
app.include_router(users.router)
app.include_router(products.router)
app.include_router(transactions.router)


# /query stays here rather than in a router: it's not CRUD on a single
# resource, it's a cross-cutting AI feature that reads from multiple
# tables depending on what the question asks. It didn't have an obvious
# router to live in, so it's kept at the top level rather than forced
# into users/products/transactions.
class NLQuery(BaseModel):
    question: str


@app.post("/query")
def natural_language_query(
    body: NLQuery,
    db=Depends(get_llm_db),
    current_user=Depends(require_role(Roles.ADMIN, Roles.MANAGER))
):
    try:
        intent = classify_intent(body.question)
    except LLMQuotaExceededError as e:
        raise HTTPException(status_code=429, detail=str(e))
    except LLMUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e))

    if intent is None:
        return {"answer": OUT_OF_SCOPE_MESSAGE}

    rows = execute_template(intent, db)
    answer = format_response(intent, rows)

    return {"answer": answer}