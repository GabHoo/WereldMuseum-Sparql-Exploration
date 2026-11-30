"""
Tests for SearchSession and SessionStore (modules/search_session.py).

Run: python -m pytest tests/
"""
from modules.search_session import SearchSession, SessionStore


def _session(store, n_items=10, n_working=4):
    items = {f"o{i}": {"id": f"o{i}", "title": f"Object {i}", "properties": {}} for i in range(n_items)}
    return SearchSession(id=store.new_id(), inputs={"keywords": "masker", "description": "", "surprise": 0.3},
                         seed=7, concepts=[], sources=[], items=items, order=list(items), n_working=n_working)


def test_working_pool_and_grow():
    s = _session(SessionStore())
    assert [i["id"] for i in s.working()] == ["o0", "o1", "o2", "o3"]
    grown = s.grow(4)
    assert [i["id"] for i in grown] == ["o4", "o5", "o6", "o7"]
    assert s.n_working == 8
    assert len(s.grow(100)) == 2 and s.n_working == s.n_candidates == 10


def test_store_survives_a_restart(tmp_path):
    store = SessionStore(str(tmp_path))
    s = _session(store)
    store.put(s)
    again = SessionStore(str(tmp_path)).get(s.id)       # a new process: read from disk
    assert again is not None and again.order == s.order and again.seed == 7
    assert again.inputs["keywords"] == "masker"


def test_map_layout_is_saved_in_placing_order(tmp_path):
    store = SessionStore(str(tmp_path))
    s = _session(store)
    s.layout.update({"o3": [0.5, -0.5], "o1": [0.0, 1.0]})
    store.put(s)
    again = SessionStore(str(tmp_path)).get(s.id)
    assert list(again.layout.items()) == [("o3", [0.5, -0.5]), ("o1", [0.0, 1.0])]


def test_evicted_sessions_come_back_from_disk_as_one_object(tmp_path):
    store = SessionStore(str(tmp_path), max_in_memory=1)
    first, second = _session(store), _session(store)
    store.put(first)
    store.put(second)                                    # evicts first from memory
    a = store.get(first.id)
    assert a is not None and a is store.get(first.id)    # same object, so the same lock


def test_unknown_and_malicious_ids(tmp_path):
    store = SessionStore(str(tmp_path))
    assert store.get("0" * 32) is None
    assert store.get("../../etc/passwd") is None
    assert store.get(None) is None


def test_without_a_directory_sessions_live_in_memory_only():
    store = SessionStore(None, max_in_memory=2)
    s = _session(store)
    store.put(s)
    assert store.get(s.id) is s
