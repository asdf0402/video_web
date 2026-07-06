from dataclasses import dataclass
from fastapi import File, Form, UploadFile


@dataclass
class ChannelCreateForm:
    avatar: UploadFile | None = File(default=None)


@dataclass
class ChannelUpdateForm:
    """채널 정보 부분 수정(multipart) — None인 필드는 건드리지 않는다(PATCH).

    dataclass Form은 pydantic validator가 없으므로 name 공백 검증은 서비스 계층이 한다.
    """
    name: str | None = Form(default=None, max_length=50)
    description: str | None = Form(default=None, max_length=1000)
    avatar: UploadFile | None = File(default=None)
