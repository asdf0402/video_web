import os

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

load_dotenv()

#---------mongo_url----------#
MONGO_URL = os.getenv("MONGO_URL")

if not MONGO_URL:
    raise ValueError("MONGO_URL이 설정되지 않았습니다.")

mongo_client = AsyncIOMotorClient(MONGO_URL)
mongo_db = mongo_client["video_web"]


def get_database():
    return mongo_db


async def create_indexes():
    db = get_database()
    await db.comments.create_index([("video_id", 1), ("created_at", -1)])
    await db.watch_history.create_index("user_id")
    await db.watch_history.create_index([("user_id", 1), ("video_id", 1)])
    await db.user_feedback.create_index([("user_id", 1), ("video_id", 1)])
    await db.channel_posts.create_index("channel_id")
