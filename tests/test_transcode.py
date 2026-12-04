"""화질 사다리 계산(services.transcode.target_resolutions) 순수 단위 테스트.

ffmpeg/ffprobe 바이너리가 필요 없는 순수 함수만 다룬다.
"""
import pytest

from video_web_src.backend.services import transcode


def test_full_ladder_for_1080():
    assert transcode.target_resolutions(1080) == [1080, 720, 480, 360]


# ── 컨테이너 allowlist(_reject_unsupported_format) — SSRF/로컬 파일 읽기 방어 ──

@pytest.mark.parametrize("format_name", [
    "mov,mp4,m4a,3gp,3g2,mj2",  # ffprobe가 mp4에 보고하는 실제 문자열
    "matroska,webm",
    "avi",
    "mpegts",
])
def test_reject_unsupported_format_allows_real_containers(format_name):
    # 정상 영상 컨테이너는 통과한다(예외 없음).
    transcode._reject_unsupported_format(format_name)


@pytest.mark.parametrize("format_name", [
    "concat",       # 로컬 파일/URL을 참조하는 플레이리스트 데무서
    "hls",          # m3u8 → 내부 URL(SSRF)
    "applehttp",
    "image2",       # file 프로토콜로 임의 경로 참조
    "lavfi",
    "",             # 포맷 미상
])
def test_reject_unsupported_format_blocks_dangerous_demuxers(format_name):
    with pytest.raises(transcode.UnsupportedMediaError):
        transcode._reject_unsupported_format(format_name)


def test_reject_unsupported_format_blocks_mixed_tokens():
    # 정상 토큰에 위험 토큰이 하나라도 섞이면 거부한다.
    with pytest.raises(transcode.UnsupportedMediaError):
        transcode._reject_unsupported_format("mp4,concat")


def test_ladder_excludes_higher_than_source():
    # 원본보다 큰 화질은 업스케일 방지를 위해 만들지 않는다.
    assert transcode.target_resolutions(720) == [720, 480, 360]
    assert transcode.target_resolutions(480) == [480, 360]


def test_non_standard_height_keeps_lower_rungs():
    # 사다리에 정확히 없는 값이어도 그 이하 단만 선택된다.
    assert transcode.target_resolutions(1000) == [720, 480, 360]


def test_source_smaller_than_lowest_rung_returns_itself():
    # 360p 미만이면 사다리가 비므로 원본 해상도 하나만 반환.
    assert transcode.target_resolutions(240) == [240]
