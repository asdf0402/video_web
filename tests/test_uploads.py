"""업로드 경로 테스트 — 크기 상한(LimitedReader)·썸네일 검증·백그라운드 트랜스코딩."""
import io

import pytest
from sqlmodel import Session, select
from starlette.datastructures import Headers, UploadFile

from video_web_src.backend.data import objects, video as video_data
from video_web_src.backend.data.exceptions import ObjectTooLarge
from video_web_src.backend.data.objects import LimitedReader
from video_web_src.backend.data.tables.category import Category
from video_web_src.backend.data.tables.channel import Channel
from video_web_src.backend.data.tables.user import User
from video_web_src.backend.data.tables.video import Video
from video_web_src.backend.data.tables.video_variant import VideoVariant
from video_web_src.backend.services import transcode, upload as upload_service


# ── LimitedReader ────────────────────────────────────────

def test_limited_reader_passes_under_cap():
    reader = LimitedReader(io.BytesIO(b"x" * 10), max_bytes=10)
    assert reader.read() == b"x" * 10


def test_limited_reader_raises_over_cap():
    reader = LimitedReader(io.BytesIO(b"x" * 11), max_bytes=10)
    with pytest.raises(ObjectTooLarge):
        reader.read()


def test_limited_reader_counts_across_chunked_reads():
    reader = LimitedReader(io.BytesIO(b"x" * 12), max_bytes=10)
    assert reader.read(6) == b"x" * 6
    with pytest.raises(ObjectTooLarge):
        reader.read(6)


# ── 썸네일 업로드(화이트리스트 + 크기 상한) ───────────────

def _upload_file(data: bytes, content_type: str, filename: str = "t.png") -> UploadFile:
    return UploadFile(
        file=io.BytesIO(data),
        filename=filename,
        headers=Headers({"content-type": content_type}),
    )


class _FakeMinio:
    """upload_fileobj가 실제 boto3처럼 스트림을 청크로 소비하는 가짜 클라이언트."""

    def __init__(self):
        self.uploads = []

    def upload_fileobj(self, fileobj, bucket, key, ExtraArgs=None):
        body = b""
        while chunk := fileobj.read(1024):
            body += chunk
        self.uploads.append((key, ExtraArgs, body))


def test_upload_thumbnail_rejects_unknown_type(monkeypatch):
    monkeypatch.setattr(video_data, "get_minio_client", lambda: _FakeMinio())
    with pytest.raises(ValueError):
        video_data.upload_thumbnail_object("vid1", _upload_file(b"<svg>", "image/svg+xml"))


def test_upload_thumbnail_enforces_size_cap(monkeypatch):
    monkeypatch.setattr(video_data, "get_minio_client", lambda: _FakeMinio())
    monkeypatch.setattr(video_data, "MAX_IMAGE_BYTES", 64)
    with pytest.raises(ObjectTooLarge):
        video_data.upload_thumbnail_object("vid1", _upload_file(b"\x00" * 128, "image/png"))


def test_upload_thumbnail_forces_extension_and_type(monkeypatch):
    fake = _FakeMinio()
    monkeypatch.setattr(video_data, "get_minio_client", lambda: fake)
    key = video_data.upload_thumbnail_object(
        "vid1", _upload_file(b"\x89PNG", "image/png", filename="이상한이름.exe")
    )
    assert key == "videos/vid1/thumbnail.png"
    stored_key, extra, body = fake.uploads[0]
    assert stored_key == key
    assert extra == {"ContentType": "image/png"}
    assert body == b"\x89PNG"


# ── process_video (백그라운드 트랜스코딩) ──────────────────
# ffmpeg/MinIO 경계를 monkeypatch하고 DB 상태 전이(processing→ready/failed)를 검증한다.

def _seed_processing_video(db: Session) -> Video:
    db.add(User(id="owner", password="x", name="소유자", email="owner@example.com"))
    channel = Channel(owner_id="owner")
    category = Category(name="cat")
    db.add(channel)
    db.add(category)
    db.commit()
    db.refresh(channel)
    db.refresh(category)
    video = Video(channel_id=channel.id, category_id=category.id, title="처리중",
                  minio_key="", status="processing")
    db.add(video)
    db.commit()
    db.refresh(video)
    return video


@pytest.fixture
def patch_transcode_external(monkeypatch, engine):
    """세션은 테스트 엔진으로, ffmpeg/MinIO 경계는 no-op/기록용 가짜로 바꾼다."""
    calls = {"cleanup": [], "raw_deleted": []}
    monkeypatch.setattr(upload_service, "_open_session", lambda: Session(engine))
    monkeypatch.setattr(objects, "download_object", lambda key, path: None)
    monkeypatch.setattr(objects, "delete_object", lambda key: calls["raw_deleted"].append(key))
    monkeypatch.setattr(transcode, "probe", lambda path: (1080, 12.0))
    monkeypatch.setattr(transcode, "transcode", lambda src, h, out: None)
    monkeypatch.setattr(transcode, "extract_thumbnail", lambda src, out, at_sec: None)
    monkeypatch.setattr(video_data, "upload_video_variant",
                        lambda vid, h, path: f"videos/{vid}/{h}p.mp4")
    monkeypatch.setattr(video_data, "upload_thumbnail_path",
                        lambda vid, path: f"videos/{vid}/thumbnail.jpg")
    monkeypatch.setattr(video_data, "delete_video_objects",
                        lambda vid: calls["cleanup"].append(vid))
    return calls


def test_process_video_happy_path(db_session, patch_transcode_external):
    video = _seed_processing_video(db_session)

    upload_service.process_video(video.id)

    db_session.expire_all()
    row = db_session.get(Video, video.id)
    assert row.status == "ready"
    assert row.duration_sec == 12
    assert row.thumbnail_key == f"videos/{video.id}/thumbnail.jpg"
    assert row.minio_key == f"videos/{video.id}/1080p.mp4"  # 최고 화질이 기본 재생 키
    resolutions = db_session.exec(
        select(VideoVariant.resolution).where(VideoVariant.video_id == video.id)
    ).all()
    assert sorted(resolutions, reverse=True) == [1080, 720, 480, 360]
    # 변환 성공 후 raw 원본은 정리된다.
    assert patch_transcode_external["raw_deleted"] == [f"videos/{video.id}/raw"]


def test_process_video_failure_marks_failed(db_session, patch_transcode_external, monkeypatch):
    def _boom(path):
        raise RuntimeError("ffprobe 실패")
    monkeypatch.setattr(transcode, "probe", _boom)
    video = _seed_processing_video(db_session)

    upload_service.process_video(video.id)

    db_session.expire_all()
    assert db_session.get(Video, video.id).status == "failed"
    assert patch_transcode_external["cleanup"] == [video.id]


def test_process_video_deleted_midway_not_resurrected(db_session, patch_transcode_external, monkeypatch, engine):
    # 트랜스코딩 도중 영상이 삭제되면 stale 행을 재-INSERT(부활)하지 말고 객체만 정리해야 한다.
    video = _seed_processing_video(db_session)
    video_id = video.id

    def _upload_and_delete(vid, h, path):
        with Session(engine) as s:
            row = s.get(Video, vid)
            if row is not None:
                s.delete(row)
                s.commit()
        return f"videos/{vid}/{h}p.mp4"

    monkeypatch.setattr(video_data, "upload_video_variant", _upload_and_delete)

    upload_service.process_video(video_id)

    db_session.expire_all()
    assert db_session.get(Video, video_id) is None  # 행이 부활하지 않는다
    assert db_session.exec(
        select(VideoVariant).where(VideoVariant.video_id == video_id)
    ).all() == []
    assert patch_transcode_external["cleanup"] == [video_id]  # 올린 객체는 정리


# ── 업로드 입력 검증(제목 길이 상한) ─────────────────────────

def test_upload_rejects_oversized_title(auth_client):
    # 제목 길이 상한 초과는 폼 검증 단계에서 422로 거부된다(MinIO 접근 전).
    client, _ = auth_client
    res = client.post(
        "/channel/upload",
        data={"title": "a" * 101, "description": "", "visibility": "public"},
        files={"file": ("v.mp4", b"data", "video/mp4")},
    )
    assert res.status_code == 422
