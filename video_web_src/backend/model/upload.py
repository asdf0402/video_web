from dataclasses import dataclass
from fastapi import File, Form, UploadFile


# 제목/설명 길이 상한. 저장소 남용과 피드/재생 응답 비대화를 막는다.
# 제목은 PATCH(VideoUpdateForm)와 동일하게 100자, 설명은 5000자.
TITLE_MAX_LENGTH = 100
DESCRIPTION_MAX_LENGTH = 5000


@dataclass
class VideoUploadForm:
    file: UploadFile = File(...)
    title: str = Form(..., max_length=TITLE_MAX_LENGTH)
    description: str = Form(default="", max_length=DESCRIPTION_MAX_LENGTH)
    visibility: str = Form(default="public")
    channel: str = Form(default="")
    thumbnail: UploadFile | None = File(default=None)
