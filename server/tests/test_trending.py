from chaupal.events import sign_event

DAY = 24 * 60 * 60


def test_trending_ranks_by_distinct_authors(store, new_key, monkeypatch):
    monkeypatch.setattr(store, "now", lambda: 10_000_000)
    spammer = new_key()
    alice = new_key()
    bob = new_key()

    for i in range(10):
        store.add_event(
            sign_event(spammer, 1, f"spam {i}", [["t", "freefood"]], created_at=9_999_000 + i)
        )
    store.add_event(sign_event(alice, 1, "quiz 1", [["t", "quiz"]], created_at=9_999_100))
    store.add_event(sign_event(bob, 1, "quiz 2", [["t", "quiz"]], created_at=9_999_200))

    assert store.trending_tags() == [
        {"tag": "quiz", "count": 2},
        {"tag": "freefood", "count": 1},
    ]


def test_trending_excludes_hidden_reports_and_banned_keys(store, new_key, monkeypatch):
    monkeypatch.setattr(store, "now", lambda: 10_000_000)
    alice = new_key()
    bob = new_key()
    carol = new_key()

    hidden = sign_event(alice, 1, "hidden post", [["t", "secret"]], created_at=9_999_000)
    store.add_event(hidden)
    store.set_hidden(hidden["id"], True)

    report = sign_event(
        bob,
        1984,
        "report",
        [["e", hidden["id"], "spam"], ["p", hidden["pubkey"]], ["t", "reporttag"]],
        created_at=9_999_100,
    )
    store.add_event(report)

    banned = sign_event(carol, 1, "banned post", [["t", "bannedtag"]], created_at=9_999_200)
    store.add_event(banned)
    store.add_member(banned["pubkey"], "carol")
    store.ban_member("carol")

    visible = sign_event(alice, 1, "visible", [["t", "campus"]], created_at=9_999_300)
    store.add_event(visible)

    assert store.trending_tags() == [{"tag": "campus", "count": 1}]


def test_trending_merges_case_insensitively(store, new_key, monkeypatch):
    monkeypatch.setattr(store, "now", lambda: 10_000_000)
    alice = new_key()
    bob = new_key()

    store.add_event(sign_event(alice, 1, "upper", [["t", "Quiz"]], created_at=9_999_000))
    store.add_event(sign_event(bob, 1, "lower", [["t", "quiz"]], created_at=9_999_100))

    assert store.trending_tags() == [{"tag": "quiz", "count": 2}]


def test_trending_seven_day_boundary(store, new_key, monkeypatch):
    now = 10_000_000
    monkeypatch.setattr(store, "now", lambda: now)
    alice = new_key()
    bob = new_key()

    too_old = sign_event(alice, 1, "old", [["t", "tooold"]], created_at=now - 7 * DAY - 1)
    on_edge = sign_event(bob, 1, "edge", [["t", "onedge"]], created_at=now - 7 * DAY)
    store.add_event(too_old)
    store.add_event(on_edge)

    assert store.trending_tags() == [{"tag": "onedge", "count": 1}]


def test_trending_endpoint_and_cache(client, store, new_key, monkeypatch):
    now = 10_000_000
    monkeypatch.setattr(store, "now", lambda: now)
    alice = new_key()

    store.add_event(sign_event(alice, 1, "first", [["t", "first"]], created_at=now - 10))
    resp1 = client.get("/api/trending")
    assert resp1.status_code == 200
    assert resp1.json() == {"tags": [{"tag": "first", "count": 1}]}

    # Within the cache window, new posts don't invalidate immediately.
    store.add_event(sign_event(new_key(), 1, "second", [["t", "second"]], created_at=now - 5))
    resp2 = client.get("/api/trending")
    assert resp2.json() == {"tags": [{"tag": "first", "count": 1}]}

    # After cache TTL expires, the new tag appears.
    now += 61
    resp3 = client.get("/api/trending")
    assert resp3.json() == {
        "tags": [
            {"tag": "first", "count": 1},
            {"tag": "second", "count": 1},
        ]
    }
