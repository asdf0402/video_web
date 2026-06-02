"""화질 사다리 계산(services.transcode.target_resolutions) 순수 단위 테스트.

ffmpeg/ffprobe 바이너리가 필요 없는 순수 함수만 다룬다.
"""
from video_web_src.backend.services import transcode


def test_full_ladder_for_1080():
    assert transcode.target_resolutions(1080) == [1080, 720, 480, 360]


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
