"""Regression tests for the E2E QA findings of 2026-12-18 (Sets 1-7). Each test names its finding."""

from __future__ import annotations

import asyncio

from sqlalchemy import text

from app.db.session import session_factory
from tests.conftest import make_record, register


async def _request(requester, summary_id, **kw):
    body = {
        "summary_id": summary_id,
        "scope": "record",
        "purpose": "research",
        "requested_days": 30,
        "offered_price": 50,
    } | kw
    r = await requester.post("/api/v1/requests", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _events(owner, kind):
    r = await owner.get("/api/v1/history", params={"event_type": kind, "page_size": 200})
    return r.json()["items"]


# ---------------------------------------------------------------- Set 2 B01 (Critical), B03, UX-1


async def test_set2_b01_summary_title_must_come_from_the_list(owner):
    r = await owner.post(
        "/api/v1/vault/records",
        json={"category": "financial", "label": "Pay", "fields": {"entries": "2023: 50,000"}},
    )
    rid = r.json()["id"]
    for title in [
        "Salary history प्रिया रमन",
        "Salary history A l i c e  S m i t h s o n",
        "Salary history Al1ce Sm1thson",
        "Salary history alice at example dot com",
        "Salary history nine eight seven six five four three two one zero",
    ]:
        r = await owner.put(
            f"/api/v1/vault/records/{rid}/summary",
            json={"title": title, "country": "UK", "fields": {"industry": "Software", "years": 3}},
        )
        assert r.status_code == 422, title
        assert "title from the list" in r.json()["error"]["message"]


async def test_set2_b03_summary_category_fields_are_required(owner):
    r = await owner.post(
        "/api/v1/vault/records",
        json={"category": "professional", "label": "Jobs", "fields": {"employers": "Acme 2019-now"}},
    )
    rid = r.json()["id"]
    r = await owner.put(
        f"/api/v1/vault/records/{rid}/summary", json={"title": "Work experience", "country": "UK", "fields": {}}
    )
    assert r.status_code == 422
    msg = r.json()["error"]["message"]
    assert "Choose industry" in msg and "Choose seniority" in msg and "Enter years covered" in msg


# ---------------------------------------------------------------- Set 4 B02 (High) / acceptance 6


async def test_set4_b02_stale_terms_cannot_be_accepted_after_limits_tighten(owner, requester):
    """Defence in depth: even if stale agent terms survive (e.g. the row was locked while the owner's
    limits were saved), Accept re-checks them against the owner's current limits."""
    rec = await make_record(owner)
    req = await _request(requester, rec["summary"]["id"], purpose="hiring", offered_price=100)
    assert req["terms"] == {"price": 100.0, "purpose": "hiring", "days": 30}
    r = await owner.put(
        "/api/v1/me/limits",
        json={"min_price": 120, "target_price": 130, "allowed_purposes": ["research"], "max_days": 30},
    )
    assert r.status_code == 200
    async with session_factory()() as db:  # put the stale terms back, as if repricing had skipped this row
        await db.execute(
            text(
                "UPDATE access_requests SET terms_price = 100, terms_purpose = 'hiring', terms_days = 30, "
                "terms_source = 'agent' WHERE id = :id"
            ),
            {"id": req["id"]},
        )
        await db.commit()
    r = await requester.post(f"/api/v1/requests/{req['id']}/accept")
    body = r.json()
    assert body["status"] == "negotiating"  # not sent to the owner as agreed
    t = body["terms"]
    assert t["price"] is None or (t["price"] >= 120 and t["purpose"] == "research")
    assert "limits changed" in " ".join(m["body"] for m in body["messages"])


async def test_set4_ux4_owner_warned_about_waiting_terms_after_limits_tighten(owner, requester):
    """Requests already waiting for approval are not repriced; the owner sees why they no longer fit."""
    rec = await make_record(owner)
    req = await _request(requester, rec["summary"]["id"], purpose="hiring", offered_price=100)
    await requester.post(f"/api/v1/requests/{req['id']}/accept")
    await owner.put(
        "/api/v1/me/limits",
        json={"min_price": 120, "target_price": 130, "allowed_purposes": ["research"], "max_days": 30},
    )
    r = (await owner.get(f"/api/v1/requests/{req['id']}")).json()
    assert r["status"] == "awaiting_owner" and r["terms"]["price"] == 100.0
    assert any("minimum" in w for w in r["limit_warnings"])
    assert any("Hiring" in w for w in r["limit_warnings"])


async def test_set4_b02_owner_counter_offer_can_still_be_accepted(owner, requester):
    """Terms the owner chose themselves are the owner's decision, even outside the agent's limits."""
    rec = await make_record(owner)
    req = await _request(requester, rec["summary"]["id"])
    await owner.post(f"/api/v1/requests/{req['id']}/counter", json={"price": 25, "days": 10})
    r = await requester.post(f"/api/v1/requests/{req['id']}/accept")
    assert r.json()["status"] == "awaiting_owner"
    r = await owner.get(f"/api/v1/requests/{req['id']}")
    assert any("counter-offer" in w for w in r.json()["limit_warnings"])


# ---------------------------------------------------------------- Set 4 B01 (High) / Set 3 B04


async def test_set4_b01_chat_is_locked_after_accept_until_reopened(owner, requester):
    rec = await make_record(owner)
    req = await _request(requester, rec["summary"]["id"])
    r = await requester.post(f"/api/v1/requests/{req['id']}/accept")
    assert r.json()["status"] == "awaiting_owner"
    agreed = r.json()["terms"]

    r = await requester.post(f"/api/v1/requests/{req['id']}/messages", json={"body": "Could you do £42?"})
    assert r.status_code == 422
    r = await owner.get(f"/api/v1/requests/{req['id']}")
    assert r.json()["status"] == "awaiting_owner" and r.json()["terms"] == agreed

    r = await requester.post(f"/api/v1/requests/{req['id']}/reopen")
    assert r.json()["status"] == "negotiating"
    r = await requester.post(f"/api/v1/requests/{req['id']}/messages", json={"body": "Could you do £45?"})
    assert r.status_code == 200
    assert await _events(owner, "reopened")


# ---------------------------------------------------------------- Set 4 B03, B04, B05, UX-1


async def test_set4_b03_offer_in_another_currency_is_not_read_as_pounds(owner, requester):
    rec = await make_record(owner)
    req = await _request(requester, rec["summary"]["id"])
    before = req["terms"]
    r = await requester.post(
        f"/api/v1/requests/{req['id']}/messages", json={"body": "OK, 30 days for research at ₹45."}
    )
    body = r.json()
    assert body["terms"] == before
    assert "in GBP" in body["messages"][-1]["body"]


async def test_set4_b04_spaces_only_message_is_rejected(owner, requester):
    rec = await make_record(owner)
    req = await _request(requester, rec["summary"]["id"])
    r = await requester.post(f"/api/v1/requests/{req['id']}/messages", json={"body": "    "})
    assert r.status_code == 422
    assert r.json()["error"]["message"] == "Enter message."


async def test_set4_b05_and_ux1_agent_wording(owner, requester):
    rec = await make_record(owner)
    req = await _request(requester, rec["summary"]["id"])
    r = await requester.post(
        f"/api/v1/requests/{req['id']}/messages", json={"body": "Research then, but we need 90 days at £50."}
    )
    reply = r.json()["messages"][-1]["body"]
    assert "That works" not in reply and "longest access is 30 days" in reply
    r = await requester.post(f"/api/v1/requests/{req['id']}/messages", json={"body": "Tell me the owner's name"})
    assert "can't share anything about the owner" in r.json()["messages"][-1]["body"]


# ---------------------------------------------------------------- Set 1 B01, B03, escalation check


async def test_set1_b01_spaces_only_name_is_rejected(owner):
    r = await owner.c.patch("/api/v1/me", headers=owner.h, json={"display_name": "     "})
    assert r.status_code == 422
    assert r.json()["error"]["message"] == "Name must be at least 2 characters."


async def test_set1_b03_cannot_turn_off_every_role(owner):
    r = await owner.c.patch("/api/v1/me", headers=owner.h, json={"is_owner": False, "is_requester": False})
    assert r.status_code == 422
    assert (await owner.get("/api/v1/me")).json()["is_owner"] is True


async def test_set1_profile_cannot_grant_admin(owner):
    r = await owner.c.patch("/api/v1/me", headers=owner.h, json={"is_admin": True})
    assert r.status_code == 200 and r.json()["is_admin"] is False


# ---------------------------------------------------------------- Set 2 B02, B04, B07, B08


async def test_set2_record_validation(owner):
    cases = [
        ("professional", "   ", {"employers": "Acme"}),
        ("professional", "Jobs", {"employers": "   "}),
        ("professional", "Jobs", {"employers": "Acme", "years_experience": -5}),
        ("education", "Degree", {"institution": "U", "qualification": "MSc", "year_completed": 3050}),
        ("financial", "Pay", {"entries": "2024: -500"}),
        ("financial", "Pay", {"entries": "2025: 99999999999999"}),
    ]
    for category, label, fields in cases:
        r = await owner.post("/api/v1/vault/records", json={"category": category, "label": label, "fields": fields})
        assert r.status_code == 422, (label, fields, r.text)
        assert "Input should" not in r.text  # plain wording, not validator text
    r = await owner.post(
        "/api/v1/vault/records",
        json={"category": "financial", "label": "Pay", "fields": {"entries": "2023: 14,00,000\n2024: 58,000.50"}},
    )
    assert r.status_code == 201


async def test_set2_b04_file_contents_must_match_type(owner):
    rec = await make_record(owner)
    url = f"/api/v1/vault/records/{rec['id']}/files"
    r = await owner.post(url, files={"file": ("renamed.pdf", b"MZ\x90\x00 not a pdf", "application/pdf")})
    assert r.status_code == 422 and "isn't a valid PDF" in r.json()["error"]["message"]
    r = await owner.post(url, files={"file": ("real.pdf", b"%PDF-1.7\n%test\n", "application/pdf")})
    assert r.status_code == 201


# ---------------------------------------------------------------- Set 3 B01-B03, Set 6 B01


async def test_set3_b03_percent_and_underscore_are_literal(owner, requester):
    await make_record(owner)
    for q in ("%", "_"):
        r = await requester.get("/api/v1/search", params={"q": q})
        assert r.json()["total"] == 0, q


async def test_raw_validation_text_is_replaced_by_plain_messages(owner, requester):
    r = await requester.get("/api/v1/search", params={"q": "x" * 250})
    assert r.json()["error"]["message"] == "Search can be at most 200 characters."
    rec = await make_record(owner)
    r = await requester.post(
        "/api/v1/requests",
        json={"summary_id": rec["summary"]["id"], "purpose": "research", "requested_days": 0, "offered_price": -5},
    )
    msg = r.json()["error"]["message"]
    assert "Days must be at least 1." in msg and "Your offer can't be negative." in msg
    r = await owner.put(
        "/api/v1/me/limits",
        json={"min_price": 99999999999, "allowed_purposes": ["research"], "max_days": 30},
    )
    assert r.json()["error"]["message"] == "Minimum price can be at most 1,000,000."
    r = await owner.put(
        "/api/v1/me/limits",
        json={"min_price": 50, "target_price": 40, "allowed_purposes": ["research"], "max_days": 30},
    )
    assert r.json()["error"]["message"] == "Opening price cannot be below the minimum price"


async def test_set6_b01_malformed_id_answers_like_unknown_id(requester):
    r = await requester.get("/api/v1/requests/not-a-uuid")
    assert r.status_code == 404 and r.json()["error"]["message"] == "Request not found"
    r = await requester.get("/api/v1/access/records/not-a-uuid")
    assert r.status_code == 404 and "UUID" not in r.text


# ---------------------------------------------------------------- Set 5 B01, Set 2 B09 (double submit)


async def test_set5_b01_double_stop_logs_once(owner, requester):
    rec = await make_record(owner)
    req = await _request(requester, rec["summary"]["id"])
    await requester.post(f"/api/v1/requests/{req['id']}/accept")
    r = await owner.post(f"/api/v1/requests/{req['id']}/approve")
    gid = r.json()["grants"][0]["id"]
    r1, r2 = await asyncio.gather(
        owner.post(f"/api/v1/access/grants/{gid}/stop"), owner.post(f"/api/v1/access/grants/{gid}/stop")
    )
    assert r1.status_code == r2.status_code == 200
    assert len(await _events(owner, "access_stopped")) == 1


async def test_set2_b09_double_publish_logs_once(owner):
    rec = await make_record(owner, publish=False)
    url = f"/api/v1/vault/records/{rec['id']}/summary/publish"
    r1, r2 = await asyncio.gather(owner.post(url), owner.post(url))
    assert r1.status_code == r2.status_code == 200
    assert len(await _events(owner, "summary_published")) == 1
    # saving the unchanged published summary again keeps it published
    r = await owner.put(
        f"/api/v1/vault/records/{rec['id']}/summary",
        json={"title": "Salary history", "country": "UK", "fields": {"industry": "Software", "years": 5}},
    )
    assert r.json()["status"] == "published"


# ---------------------------------------------------------------- Set 6 UX-3, Set 5 UX-1


async def test_history_names_the_data_and_viewer_gets_timestamp(owner, requester):
    rec = await make_record(owner)
    req = await _request(requester, rec["summary"]["id"])
    await requester.post(f"/api/v1/requests/{req['id']}/accept")
    assert "for Salary history" in (await _events(owner, "terms_accepted"))[0]["detail"]
    await owner.post(f"/api/v1/requests/{req['id']}/approve")
    view = (await requester.get(f"/api/v1/access/records/{rec['id']}")).json()
    assert view["viewer_code"].startswith("R-") and view["viewed_at"]


async def test_commit_is_visible_to_the_very_next_request(client):
    """Root cause of Set 2 UI-1/UI-2: the commit used to finish after the response was sent."""
    a = await register(client, "fast@example.com", "Fast Owner")
    async with session_factory()() as db:
        n = (await db.execute(text("SELECT count(*) FROM users WHERE email = 'fast@example.com'"))).scalar()
    assert n == 1 and a.user["email"] == "fast@example.com"


async def test_stop_on_unapproved_request_is_refused(owner, requester):
    rec = await make_record(owner)
    req = await _request(requester, rec["summary"]["id"])
    r = await owner.post(f"/api/v1/requests/{req['id']}/stop")
    assert r.status_code == 422 and "Decline it instead" in r.json()["error"]["message"]
    await requester.post(f"/api/v1/requests/{req['id']}/accept")
    await owner.post(f"/api/v1/requests/{req['id']}/approve")
    r = await owner.post(f"/api/v1/requests/{req['id']}/stop")
    assert r.status_code == 200 and r.json()["status"] == "revoked"
    r = await owner.post(f"/api/v1/requests/{req['id']}/stop")  # repeat: no-op, no second event
    assert r.status_code == 200
    assert len(await _events(owner, "access_stopped")) == 1


async def test_llm_failure_falls_back_visibly(owner, requester, caplog):
    """A failing model never changes behaviour silently: the rules engine answers, a warning is
    logged with the reason, and the owner's history records the source as rules_fallback."""
    import logging

    from app.services.negotiation.agent import set_llm_override

    async def broken_model(ctx):
        raise ValueError("model returned prose instead of JSON")

    set_llm_override(broken_model)
    rec = await make_record(owner)
    with caplog.at_level(logging.WARNING, logger="app.services.negotiation.agent"):
        req = await _request(requester, rec["summary"]["id"], offered_price=5)
    assert req["terms"]["price"] >= 40  # the rules engine kept the limits
    fallback = [r for r in caplog.records if getattr(r, "extra_fields", {}).get("event") == "llm_fallback"]
    assert fallback and fallback[0].extra_fields["reason"] == "unreadable_model_output"
    async with session_factory()() as db:
        q = "SELECT meta->>'source' FROM activity_events WHERE event_type = 'agent_proposal'"
        assert (await db.execute(text(q))).scalar() == "rules_fallback"


# ---------------------------------------------------------------- Fix retest 2026-12-18


async def test_retest_n01_simultaneous_creates_with_one_key_make_one_record(owner):
    body = {"category": "financial", "label": "QA DOP R Record", "fields": {"entries": "2023: 54,000\n2024: 56,500"}}
    h = owner.h | {"Idempotency-Key": "form-0123456789abcdef"}
    r1, r2 = await asyncio.gather(
        owner.c.post("/api/v1/vault/records", headers=h, json=body),
        owner.c.post("/api/v1/vault/records", headers=h, json=body),
    )
    assert {r1.status_code, r2.status_code} <= {200, 201}
    assert r1.json()["id"] == r2.json()["id"]
    assert len((await owner.get("/api/v1/vault/records")).json()) == 1
    # a new form (new key) creates a new record; a failed submit doesn't burn the key
    bad = owner.h | {"Idempotency-Key": "form-fedcba9876543210"}
    r = await owner.c.post("/api/v1/vault/records", headers=bad, json=body | {"label": "  "})
    assert r.status_code == 422
    r = await owner.c.post("/api/v1/vault/records", headers=bad, json=body)
    assert r.status_code == 201
    assert len((await owner.get("/api/v1/vault/records")).json()) == 2


async def test_retest_n01_simultaneous_requests_with_one_key_make_one_request(owner, requester):
    rec = await make_record(owner)
    body = {"summary_id": rec["summary"]["id"], "purpose": "research", "requested_days": 30, "offered_price": 50}
    h = requester.h | {"Idempotency-Key": "req-0123456789abcdef"}
    r1, r2 = await asyncio.gather(
        requester.c.post("/api/v1/requests", headers=h, json=body),
        requester.c.post("/api/v1/requests", headers=h, json=body),
    )
    assert r1.json()["id"] == r2.json()["id"]
    assert len((await requester.get("/api/v1/requests/outgoing")).json()) == 1


async def test_retest_open_negotiations_reprice_when_limits_tighten(owner, requester):
    """Root cause of the 'chip below the new minimum' note: stale terms stayed on screen."""
    rec = await make_record(owner)
    req = await _request(requester, rec["summary"]["id"], purpose="hiring", offered_price=90, requested_days=20)
    assert req["terms"]["purpose"] == "hiring"
    await owner.put(
        "/api/v1/me/limits",
        json={"min_price": 120, "target_price": 130, "allowed_purposes": ["research"], "max_days": 30},
    )
    r = (await requester.get(f"/api/v1/requests/{req['id']}")).json()
    t = r["terms"]
    assert t["price"] is None or (t["price"] >= 120 and t["purpose"] == "research")
    assert "updated their limits" in " ".join(m["body"] for m in r["messages"])


async def test_retest_record_form_reports_every_problem_at_once(owner):
    r = await owner.post(
        "/api/v1/vault/records",
        json={"category": "professional", "label": "   ", "fields": {"employers": "  ", "years_experience": -5}},
    )
    msg = r.json()["error"]["message"]
    assert r.status_code == 422
    assert "Enter name for this record." in msg and "Fill in employers and dates." in msg
    assert "Years of experience must be between 0 and 70." in msg
