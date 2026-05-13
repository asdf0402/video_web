import os 
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlmodel import Field, Session, SQLModel, create_engine, select

from dotenv import load_dotenv  

load_dotenv()   
database_url = os.getenv("DATABASE_URL")

if not database_url:
    raise ValueError("database_url이 설정되지 않았습니다.")
else:
    postgresql_engine = create_engine(database_url, echo=os.getenv("ENV") != "production")

def create_db_and_tables():
    SQLModel.metadata.create_all(postgresql_engine)

def get_session():
    with Session(postgresql_engine) as session:
        yield session

SessionDep = Annotated[Session, Depends(get_session)]