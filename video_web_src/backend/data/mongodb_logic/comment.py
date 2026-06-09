from bson import ObjectId
from bson.errors import InvalidId

from ..mongodb_doc import CommentDocument
from ..mongodb_init import get_database


async def add_comment(video_id: str, user_id: str, text: str) -> dict:
    """댓글 한 건을 저장하고, 저장된 문서를 반환한다(_id는 str로 변환).

    문서 형태/기본값(created_at 등)은 CommentDocument가 책임진다.
    """
    doc = CommentDocument(video_id=video_id, user_id=user_id, text=text).model_dump()
    db = get_database()
    result = await db.comments.insert_one(doc)
    doc["_id"] = str(result.inserted_id)
    return doc


async def get_comments(video_id: str, limit: int = 50) -> list[dict]:
    """한 영상의 댓글을 최신순으로 반환한다(_id는 str로 정규화)."""
    db = get_database()
    cursor = db.comments.find({"video_id": video_id}).sort("created_at", -1).limit(limit)
    docs = await cursor.to_list(length=limit)
    for doc in docs:
        doc["_id"] = str(doc["_id"])
    return docs


async def delete_comment(video_id: str, comment_id: str, user_id: str) -> bool:
    """본인이 쓴 댓글만 삭제한다. 삭제됐으면 True, 없거나 본인 것이 아니면 False.

    video_id도 필터에 넣어 URL 경로의 영상에 달린 댓글만 지워지게 한다(경로 계약과 일치).
    잘못된 형식의 comment_id는 ObjectId 변환에서 막고 False를 돌려준다.
    """
    try:
        oid = ObjectId(comment_id)
    except (InvalidId, TypeError):
        return False
    db = get_database()
    result = await db.comments.delete_one({"_id": oid, "video_id": video_id, "user_id": user_id})
    return result.deleted_count > 0
