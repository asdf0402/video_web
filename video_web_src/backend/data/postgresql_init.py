import os
from typing import Annotated

from fastapi import Depends
from sqlmodel import Session, SQLModel, create_engine
from dotenv import load_dotenv

load_dotenv()

#---------postgresql_url----------#
postgresql_url = os.getenv("POSTGRESQL_URL")

if not postgresql_url:
    raise ValueError("postgresql_url이 설정되지 않았습니다.")

postgresql_engine = create_engine(postgresql_url, echo=os.getenv("ENV") != "production")


def create_db_and_tables():
    SQLModel.metadata.create_all(postgresql_engine)


def get_session():
    with Session(postgresql_engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
