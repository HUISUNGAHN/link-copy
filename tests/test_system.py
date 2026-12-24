from linkshare import system, app


def test_parse_protocol():
    assert system.parse_protocol("linkshare://download?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3DdQw4w9WgXcQ") \
        == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert system.parse_protocol("linkshare:https://youtu.be/dQw4w9WgXcQ") == "https://youtu.be/dQw4w9WgXcQ"
    assert system.parse_protocol("https://youtu.be/x") is None


def test_args():
    link, mini = app.parse_args(["x", "--minimized"])
    assert link is None and mini
    link, mini = app.parse_args(["x", "linkshare://download?url=https%3A%2F%2Fyoutu.be%2FdQw4w9WgXcQ"])
    assert link == "https://youtu.be/dQw4w9WgXcQ" and not mini


def test_bookmark_page(tmp_path, monkeypatch):
    monkeypatch.setenv("YTSHARE_DATA_DIR", str(tmp_path))
    html = open(system.bookmark_page(), encoding="utf-8").read()
    assert system.BOOKMARKLET in html and "링크 공유로 받기" in html
