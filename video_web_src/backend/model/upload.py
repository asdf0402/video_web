from dataclasses import dataclass
from fastapi import File, Form, UploadFile


@dataclass
class VideoUploadForm:
    file: UploadFile = File(...)
    title: str = Form(...)
    description: str = Form(default="")
    visibility: str = Form(default="public")
    channel: str = Form(default="")
    thumbnail: UploadFile | None = File(default=None)
