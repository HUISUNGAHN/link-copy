"""다운로드 옵션 → yt-dlp 인자, 오류 판별, 진행률 해석. Qt 의존성이 없어 단위 테스트 대상."""
from __future__ import annotations

from decimal import Decimal

VIDEO = "VIDEO"
AUDIO = "AUDIO"

RESOLUTIONS = [2160, 1440, 1080, 720, 480, 360]
RESOLUTION_HINTS = {
    2160: "4K",
    1440: "QHD",
    1080: "FHD · 추천",
    720: "HD",
    480: "데이터 절약",
    360: "최소",
}
SAMPLE_RATES = [48000, 44100, 32000, 22050]
SAMPLE_RATE_HINTS = {
    48000: "최고 음질",
    44100: "CD 음질 · 추천",
    32000: "보통",
    22050: "작은 용량",
}
DEFAULT_RESOLUTION = 1080
DEFAULT_SAMPLE_RATE = 44100

# yt-dlp가 진행률을 이 접두어로 한 줄씩 출력하게 한다 (--progress-template)
PROGRESS_PREFIX = "[ytshare]"
PROGRESS_TEMPLATE = (
    "download:" + PROGRESS_PREFIX +
    " %(progress.downloaded_bytes)s %(progress.total_bytes)s %(progress.total_bytes_estimate)s"
)


def format_khz(sample_rate: int) -> str:
    """44100 → "44.1", 48000 → "48", 22050 → "22.05" """
    value = (Decimal(sample_rate) / Decimal(1000)).normalize()
    text = format(value, "f")
    return text


def option_label(media_type: str, resolution: int | None, sample_rate: int | None) -> str:
    """리스트·버튼에 쓰는 형식 이름: "영상 1080p", "음성 44.1 kHz" """
    if media_type == AUDIO:
        return f"음성 {format_khz(sample_rate or DEFAULT_SAMPLE_RATE)} kHz"
    return f"영상 {resolution or DEFAULT_RESOLUTION}p"


def ytdlp_args(media_type: str, resolution: int | None, sample_rate: int | None) -> list[str]:
    """사용자가 고른 옵션을 yt-dlp 인자 목록으로 바꾼다 (URL·출력 경로 제외)."""
    args = [
        "--no-playlist",
        "--no-mtime",
        # YouTube 봇 확인("Sign in to confirm you're not a bot") 완화:
        # IPv6는 대역 단위로 평가돼 걸리기 쉬워 IPv4 사용, 정보 조회 요청 사이 1초 간격
        "--force-ipv4",
        "--sleep-requests", "1",
        # 진행률을 한 줄씩, 색 없이, UTF-8로 받는다
        "--newline",
        "--color", "never",
        "--encoding", "utf-8",
        "--progress-template", PROGRESS_TEMPLATE,
    ]
    if media_type == AUDIO:
        sr = sample_rate or DEFAULT_SAMPLE_RATE
        args += [
            "-f", "ba/b",
            "-x",
            "--audio-format", "mp3",
            "--audio-quality", "0",
            # ffmpeg 재인코딩 시 sampling rate 지정
            "--postprocessor-args", f"ExtractAudio:-ar {sr}",
            # 썸네일을 MP3 앨범 아트로 넣는다 (YouTube 썸네일은 webp가 많아 jpg로 변환)
            "--embed-thumbnail",
            "--convert-thumbnails", "jpg",
        ]
    else:
        h = resolution or DEFAULT_RESOLUTION
        args += [
            # mp4(H.264)+m4a 우선 → 안 되면 아무 코덱 → 단일 파일 → 최후의 best
            "-f", f"bv*[height<={h}][ext=mp4]+ba[ext=m4a]/bv*[height<={h}]+ba/b[height<={h}]/b",
            "--merge-output-format", "mp4",
        ]
    return args


def parse_progress(line: str) -> float | None:
    """진행률 줄 → 0~100. 진행률 줄이 아니거나 크기를 모르면 None."""
    line = line.strip()
    if not line.startswith(PROGRESS_PREFIX):
        return None
    parts = line[len(PROGRESS_PREFIX):].split()
    if len(parts) < 3:
        return None

    def num(text: str) -> float | None:
        try:
            value = float(text)
        except ValueError:  # "NA"
            return None
        return value if value > 0 else None

    done = num(parts[0])
    total = num(parts[1]) or num(parts[2])
    if done is None or total is None:
        return None
    return max(0.0, min(100.0, done * 100.0 / total))


def is_bot_check(message: str | None) -> bool:
    """YouTube 봇 확인 오류인지 ("Sign in to confirm you're not a bot")"""
    if not message:
        return False
    m = message.lower().replace("’", "'")
    return (
        "confirm you're not a bot" in m
        or "confirm youre not a bot" in m
        or ("sign in to confirm" in m and "bot" in m)
    )


def is_forbidden(message: str | None) -> bool:
    """HTTP 403 (오래된 yt-dlp나 일시적 차단)"""
    return bool(message) and "403" in message


def is_thumbnail_error(message: str | None) -> bool:
    """썸네일 받기·변환·넣기 단계의 오류인지 (이때 음성 파일은 이미 만들어져 있다)"""
    if not message:
        return False
    m = message.lower()
    return "embedthumbnail" in m or "thumbnailsconvertor" in m or "thumbnail" in m


def summarize_error(raw: str | None) -> str | None:
    """yt-dlp의 긴 오류 출력에서 사용자에게 보여줄 한 줄을 고른다."""
    if not raw or not raw.strip():
        return None
    lines = [l.strip() for l in raw.splitlines() if l.strip()]
    errors = [l for l in lines if l.startswith("ERROR")]
    line = errors[-1] if errors else lines[-1]
    return line[:300] + "…" if len(line) > 300 else line


def friendly_error(raw: str | None) -> str:
    """리스트에 보여줄 짧은 실패 사유"""
    summary = summarize_error(raw) or "알 수 없는 오류"
    if is_bot_check(raw):
        return "YouTube가 잠시 막았어요 · 잠시 후 다시 시도"
    if is_forbidden(raw):
        return "YouTube가 거부했어요(403) · 엔진 업데이트 후 다시 시도"
    if "unsupported url" in summary.lower():
        return "지원하지 않는 링크예요"
    if "video unavailable" in summary.lower() or "private video" in summary.lower():
        return "볼 수 없는 영상이에요(비공개·삭제)"
    if "unable to download" in summary.lower() or "timed out" in summary.lower() or "network" in summary.lower():
        return "네트워크 오류 · 연결을 확인하고 다시 시도"
    return summary.removeprefix("ERROR: ")
