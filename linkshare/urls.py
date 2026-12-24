"""공유·복사된 텍스트에서 URL 찾기, YouTube 영상 ID·썸네일 주소. 단위 테스트 대상."""
from __future__ import annotations

import re
from urllib.parse import parse_qs, quote, urlparse

_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_TRAILING = ".,;:!?)]}>。，"
_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YT_HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com")


def extract_url(text: str | None) -> str | None:
    """텍스트에서 첫 번째 http(s) 주소. 끝의 문장부호는 뺀다."""
    if not text:
        return None
    m = _URL.search(text)
    if not m:
        return None
    url = m.group(0).rstrip(_TRAILING)
    return url or None


def is_youtube(url: str | None) -> bool:
    if not url:
        return False
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in _YT_HOSTS)


def video_id(url: str | None) -> str | None:
    """YouTube 링크의 11자리 영상 ID (watch?v=, youtu.be/, shorts/, live/, embed/)"""
    if not is_youtube(url):
        return None
    p = urlparse(url)
    host = (p.hostname or "").lower()
    parts = [s for s in p.path.split("/") if s]
    candidate = None
    if host.endswith("youtu.be"):
        candidate = parts[0] if parts else None
    elif parts and parts[0] in ("shorts", "live", "embed", "v") and len(parts) > 1:
        candidate = parts[1]
    else:
        candidate = (parse_qs(p.query).get("v") or [None])[0]
    return candidate if candidate and _ID.match(candidate) else None


def youtube_link_in(text: str | None) -> str | None:
    """복사한 텍스트에 YouTube 영상 링크가 있으면 그 주소"""
    url = extract_url(text)
    return url if video_id(url) else None


def thumbnail_url(url: str | None) -> str | None:
    """YouTube 링크면 i.ytimg.com 썸네일 주소 (YouTube에 추가 요청 없음)"""
    vid = video_id(url)
    return f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else None


def oembed_url(url: str) -> str | None:
    """미리보기 제목용 YouTube oEmbed 주소"""
    if not is_youtube(url):
        return None
    return "https://www.youtube.com/oembed?format=json&url=" + quote(url, safe="")


def short_display(url: str) -> str:
    """"https://www.youtu.be/abc" → "youtu.be/abc" """
    p = urlparse(url)
    host = (p.hostname or "").removeprefix("www.").removeprefix("m.")
    rest = p.path + (("?" + p.query) if p.query else "")
    return (host + rest)[:80]
