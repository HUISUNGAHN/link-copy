from linkshare import urls as u


def test_extract():
    assert u.extract_url("보세요 https://youtu.be/dQw4w9WgXcQ?si=abc.") == "https://youtu.be/dQw4w9WgXcQ?si=abc"
    assert u.extract_url("링크 없음") is None
    assert u.extract_url(None) is None


def test_video_id_forms():
    vid = "dQw4w9WgXcQ"
    for link in (f"https://www.youtube.com/watch?v={vid}&t=3", f"https://youtu.be/{vid}",
                 f"https://m.youtube.com/shorts/{vid}", f"https://www.youtube.com/live/{vid}?x=1",
                 f"https://www.youtube.com/embed/{vid}", f"https://music.youtube.com/watch?v={vid}"):
        assert u.video_id(link) == vid, link
    assert u.video_id("https://www.youtube.com/@channel") is None
    assert u.video_id("https://example.com/watch?v=dQw4w9WgXcQ") is None
    assert u.video_id("https://notyoutube.com/watch?v=dQw4w9WgXcQ") is None


def test_youtube_link_in_and_thumb():
    assert u.youtube_link_in("공유: https://youtu.be/dQw4w9WgXcQ") == "https://youtu.be/dQw4w9WgXcQ"
    assert u.youtube_link_in("https://example.com") is None
    assert u.thumbnail_url("https://youtu.be/dQw4w9WgXcQ") == "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg"
    assert u.oembed_url("https://youtu.be/dQw4w9WgXcQ").startswith("https://www.youtube.com/oembed?")
    assert u.short_display("https://www.youtube.com/watch?v=abc") == "youtube.com/watch?v=abc"
