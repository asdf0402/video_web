"""ffmpeg/ffprobe(시스템 바이너리)를 subprocess로 호출하는 트랜스코딩 헬퍼.

별도 파이썬 라이브러리 없이 시스템에 설치된 ffmpeg를 직접 쓴다.
(설치: `sudo apt install -y ffmpeg`)
"""
import json
import logging
import os
import subprocess

log = logging.getLogger(__name__)

# 표준 화질 사다리(세로 픽셀, 높은 순). 원본보다 큰 화질은 만들지 않는다(업스케일 방지).
RESOLUTION_LADDER = [1080, 720, 480, 360]

# 깨진 파일이 인코더를 무한 대기시키지 않도록 timeout을 둔다(초). .env로 조정 가능.
FFMPEG_TIMEOUT_SEC = int(os.getenv("FFMPEG_TIMEOUT_SEC", "1800"))
FFPROBE_TIMEOUT_SEC = int(os.getenv("FFPROBE_TIMEOUT_SEC", "60"))

# 신뢰 불가 업로드를 ffmpeg/ffprobe가 열 때의 SSRF·로컬 파일 읽기를 막는 두 겹 방어.
#
# ① -protocol_whitelist file — http/tcp/data 등 네트워크·외부 프로토콜을 전부 차단한다.
#    업로드 원본은 우리가 MinIO에서 내려받은 단일 로컬 파일뿐이라 file 하나로 충분하며,
#    concat/hls 스크립트가 참조하는 http URL(SSRF)이나 외부 리소스 접근이 봉쇄된다.
# ② 컨테이너 allowlist(_reject_unsupported_format) — 프로토콜을 file로 묶어도
#    concat/hls/image2 같은 데무서는 file 프로토콜로 /etc/passwd 등 로컬 파일을 참조해
#    그 내용을 출력물에 끼워 넣을 수 있다. 그래서 ffprobe로 컨테이너를 먼저 확인하고
#    실제 영상 포맷이 아니면 변환 전에 거부한다.
PROTOCOL_WHITELIST = "file"

# ffprobe format_name(콤마 구분)의 토큰이 전부 이 집합에 속할 때만 변환을 진행한다.
# 실제 영상 컨테이너만 허용하고 concat/hls/image2/webvtt/lavfi 등은 배제한다.
ALLOWED_FORMAT_TOKENS = frozenset({
    "mov", "mp4", "m4a", "3gp", "3g2", "mj2", "m4v",
    "matroska", "webm", "avi", "flv", "mpegts", "mpeg", "asf", "ogg",
})


class TranscodeError(RuntimeError):
    """ffmpeg/ffprobe가 0이 아닌 코드로 종료했거나 timeout으로 중단됐을 때 발생."""


class UnsupportedMediaError(TranscodeError):
    """업로드 컨테이너가 허용 목록에 없을 때(잠재적 SSRF/로컬 파일 읽기 벡터)."""


def _reject_unsupported_format(format_name: str) -> None:
    """ffprobe가 보고한 컨테이너가 허용 목록 밖이면 UnsupportedMediaError를 던진다."""
    tokens = {t.strip() for t in format_name.split(",") if t.strip()}
    if not tokens or not tokens <= ALLOWED_FORMAT_TOKENS:
        log.warning("허용되지 않은 업로드 컨테이너 거부: %r", format_name)
        raise UnsupportedMediaError(
            f"지원하지 않는 미디어 형식입니다: {format_name or 'unknown'}"
        )


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        # subprocess.run은 timeout 시 자식 프로세스를 kill 후 TimeoutExpired를 던지므로
        # 좀비/워커 영구 점유가 남지 않는다.
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        log.error("명령 timeout(%ds): %s", timeout, " ".join(cmd))
        raise TranscodeError(f"명령이 {timeout}초 안에 끝나지 않아 중단했습니다.")
    if proc.returncode != 0:
        log.error("명령 실패: %s\n%s", " ".join(cmd), proc.stderr[-2000:])
        raise TranscodeError(proc.stderr[-500:])
    return proc


def probe(src_path: str) -> tuple[int, int]:
    """원본의 (세로 해상도[px], 길이[초])를 반환한다.

    컨테이너 포맷을 함께 확인해, 실제 영상이 아닌 입력(concat/hls/image2 등 SSRF·로컬
    파일 읽기에 악용될 수 있는 데무서)은 UnsupportedMediaError로 거부한다.
    """
    proc = _run([
        "ffprobe", "-v", "error",
        "-protocol_whitelist", PROTOCOL_WHITELIST,
        "-select_streams", "v:0",
        "-show_entries", "stream=height",
        "-show_entries", "format=duration,format_name",
        "-of", "json", src_path,
    ], timeout=FFPROBE_TIMEOUT_SEC)
    data = json.loads(proc.stdout)
    _reject_unsupported_format(data.get("format", {}).get("format_name", ""))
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
        "ffmpeg", "-y",
        "-protocol_whitelist", PROTOCOL_WHITELIST,
        "-i", src_path,
        "-vf", f"scale=-2:{height}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        out_path,
    ], timeout=FFMPEG_TIMEOUT_SEC)


def extract_thumbnail(src_path: str, out_path: str, at_sec: float = 1.0) -> None:
    """원본의 한 프레임을 뽑아 썸네일(jpg, 세로 480px)로 저장한다."""
    _run([
        "ffmpeg", "-y",
        "-protocol_whitelist", PROTOCOL_WHITELIST,
        "-ss", str(max(0.0, at_sec)), "-i", src_path,
        "-frames:v", "1", "-vf", "scale=-2:480", "-q:v", "3",
        out_path,
    ], timeout=FFMPEG_TIMEOUT_SEC)
