from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
import os
from dotenv import load_dotenv

load_dotenv()

# Main engine — full privileges
DATABASE_URL = os.getenv("DATABASE_URL")
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autocommit=False , autoflush=False)

# Read-only engine — LLM queries only
LLM_DATABASE_URL = os.getenv("LLM_DATABASE_URL")
llm_engine = create_engine(LLM_DATABASE_URL, pool_pre_ping=True)
LLMSessionLocal = sessionmaker(bind=llm_engine)

Base = declarative_base()


# Shared DB session dependencies — single source of truth.
# Previously main.py and auth.py each defined their own copy of get_db;
# routers import from here instead so there's only one definition to keep
# in sync.
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_llm_db():
    db = LLMSessionLocal()
    try:
        yield db
    finally:
        db.close()