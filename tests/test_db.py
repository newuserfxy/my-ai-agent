import db


def test_db_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    db.init_db()

    db.touch_session("s1", "你好")
    db.add_message("s1", "user", "你好")
    db.add_message("s1", "assistant", "你好呀")

    hist = db.get_history("s1")
    assert len(hist) == 2
    assert hist[0] == {"role": "user", "content": "你好"}

    sessions = db.list_sessions()
    assert len(sessions) == 1
    assert sessions[0]["title"] == "你好"
    assert sessions[0]["messages"] == 2

    s = db.get_session("s1")
    assert s["title"] == "你好"
    assert len(s["messages"]) == 2

    db.delete_session("s1")
    assert db.list_sessions() == []


def test_history_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t2.db"))
    db.init_db()
    db.touch_session("s2")
    for i in range(15):
        db.add_message("s2", "user", str(i))
    hist = db.get_history("s2", limit=10)
    assert len(hist) == 10
    assert hist[-1]["content"] == "14"


def test_chat_messages_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "chat.db"))
    db.init_db()

    msgs = [{"role": "system", "content": "sys"},
            {"role": "user", "content": "hi"}]
    db.save_chat_messages("c1", msgs)
    assert db.get_chat_messages("c1") == msgs

    msgs.append({"role": "assistant", "content": "hello"})
    db.save_chat_messages("c1", msgs)
    assert len(db.get_chat_messages("c1")) == 3

    db.delete_chat_session("c1")
    assert db.get_chat_messages("c1") is None

