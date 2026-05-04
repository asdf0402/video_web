from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlmodel import Field, Session, SQLModel, create_engine, select

class User(SQLModel, table=True):
    id: str | None = Field(primary_key=True, default=None)
    password: str
    name: str 
    email: str