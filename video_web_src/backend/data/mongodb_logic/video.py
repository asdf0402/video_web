from ..mongodb_init import get_database


async def delete_video_documents(video_id: str) -> None:
    db = get_database()
    await db.comments.delete_many({"video_id": video_id})
    await db.watch_history.delete_many({"video_id": video_id})
    await db.user_feedback.delete_many({"video_id": video_id})
