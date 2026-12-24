from linkshare import db


def test_queue_order_and_states(tmp_path):
    d = db.Database(tmp_path / "t.db")
    a = d.insert("u1", None, "VIDEO", 1080, None)
    b = d.insert("u2", "t", "AUDIO", None, 44100)
    assert d.next_queued(set()).id == a
    assert d.next_queued({a}).id == b
    d.update(a, status=db.RUNNING)
    d.reset_running()
    assert d.get(a).status == db.QUEUED
    d.update(b, status=db.FAILED, error="x", finished_at=1.0)
    d.requeue(b)
    item = d.get(b)
    assert item.status == db.QUEUED and item.error is None and item.finished_at is None
    assert [i.id for i in d.all()][0] == b
    d.delete([a, b])
    assert d.all() == []
    d.close()
