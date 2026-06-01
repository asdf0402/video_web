"""ffmpeg/ffprobe(시스템 바이너리)를 subprocess로 호출하는 트랜스코딩 헬퍼.

별도 파이썬 라이브러리 없이 시스템에 설치된 ffmpeg를 직접 쓴다.
(설치: `sudo apt install -y ffmpeg`)
"""
import json
import logging
import subprocess

log = logging.getLogger(__name__)

# 표준 화질 사다리(세로 픽셀, 높은 순). 원본보다 큰 화질은 만들지 않는다(업스케일 방지).
RESOLUTION_LADDER = [1080, 720, 480, 360]


class TranscodeError(RuntimeError):
    """ffmpeg/ffprobe가 0이 아닌 코드로 종료했을 때 발생."""


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        log.error("명령 실패: %s\n%s", " ".join(cmd), proc.stderr[-2000:])
        raise TranscodeError(proc.stderr[-500:])
    return proc


def probe(src_path: str) -> tuple[int, int]:
    """원본의 (세로 해상도[px], 길이[초])를 반환한다."""
    proc = _run([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=height",
        "-show_entries", "format=duration",
        "-of", "json", src_path,
    ])
    data = json.loads(proc.stdout)
    height = int(data["streams"][0]["height"])
    duration = int(float(data.get("format", {}).get("duration", 0) or 0))
    return height, duration


def target_resolutions(src_height: int) -> list[int]:
    """원본 해상도 이하의 화질 목록(높은 순). 원본이 360p보다 작으면 원본 해상도 하나만."""
    targets = [h for h in RESOLUTION_LADDER if h <= src_height]
    return targets or [src_height]


def transcode(src_path: str, height: int, out_path: str) -> None:
    """원본을 지정 세로 해상도의 mp4(H.264/AAC)로 변환한다. 가로는 비율 유지(짝수 보정)."""
    _run([
        "ffmpeg", "-y", "-i", src_path,
        "-vf", f"scale=-2:{height}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        out_path,
    ])


def extract_thumbnail(src_path: str, out_path: str, at_sec: float = 1.0) -> None:
    """원본의 한 프레임을 뽑아 썸네일(jpg, 세로 480px)로 저장한다."""
    _run([
        "ffmpeg", "-y", "-ss", str(max(0.0, at_sec)), "-i", src_path,
        "-frames:v", "1", "-vf", "scale=-2:480", "-q:v", "3",
        out_path,
    ])
