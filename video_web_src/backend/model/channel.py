from dataclasses import dataclass
from fastapi import File, UploadFile


@dataclass
class ChannelCreateForm:
    avatar: UploadFile | None = File(default=None)
