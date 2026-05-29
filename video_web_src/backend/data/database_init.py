import os 
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlmodel import Field, Session, SQLModel, create_engine, select

from minio import Minio

from dotenv import load_dotenv  

load_dotenv()   

#---------postgresql_url----------#
postgresql_url = os.getenv("POSTGRESQL_URL")

if not postgresql_url:
    raise ValueError("postgresql_url이 설정되지 않았습니다.")
else:
    postgresql_engine = create_engine(postgresql_url, echo=os.getenv("ENV") != "production")

def create_db_and_tables():
    SQLModel.metadata.create_all(postgresql_engine)

def get_session():
    with Session(postgresql_engine) as session:
        yield session

SessionDep = Annotated[Session, Depends(get_session)]

#--------MinIO-----------------#

MIOIO_ENDPOINT = os.getenv("MIOIO_ENDPOINT", "localhost:9000")
MIOIO_ACCESS_KEY = os.getenv("MIOIO_ACCESS_KEY")
MIOIO_SECRET_KEY = os.getenv("MIOIO_SECRET_KEY")

if not MIOIO_ACCESS_KEY or not MIOIO_SECRET_KEY:
    raise ValueError("MinIO 환경변수가 설정되지 않았습니다.")

minio_client = Minio(
    MIOIO_ENDPOINT,
    access_key=MIOIO_ACCESS_KEY,
    secret_key=MIOIO_SECRET_KEY,
    secure=False
)




#----------MongoDB-------------#

from motor.motor_asyncio import AsyncIOMotorClient

MONGO_URL = os.getenv("MONGO_URL")

if not MONGO_URL:
    raise ValueError("MongoDB 환경변수가 설정되지 않았습니다.")

mongo_client = AsyncIOMotorClient(MONGO_URL)
mongo_db = mongo_client["video_web"]