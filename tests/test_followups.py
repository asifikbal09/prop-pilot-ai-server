import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from app.integrations.email.dependencies import get_email_sender
from app.main import app
from tests.conftest import bearer
from tests.test_leads import LEADS, sample_lead
from tests.test_properties import PROPERTIES, sample_property

FOLLOWUPS = "/api/v1/followups"


class FakeEmailSender:
    def __init__(self, fail_with: Exception | None = None) -> None:
        self.sent: list[dict[str, str]] = []
        self.fail_with = fail_with

    async def send(self, to_email: str, subject: str, body: str) -> None:
        if self.fail_with is not None:
            raise self.fail_with
        self.sent.append({"to": to_email, "subject": subject, "body": body})


@pytest.fixture
def fake_email():
    sender = FakeEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: sender
    try:
        yield sender
    finally:
        app.dependency_overrides.pop(get_email_sender, None)


async def _make_lead(client: AsyncClient, admin_token: str, **overrides) -> dict:
    res = await client.post(
        LEADS, headers=bearer(admin_token), json=sample_lead(**overrides)
    )
    assert res.status_code == 201, res.text
    return res.json()


async def _make_property(client: AsyncClient, admin_token: str, **overrides) -> dict:
    res = await client.post(
        PROPERTIES, headers=bearer(admin_token), json=sample_property(**overrides)
    )
    assert res.status_code == 201, res.text
    return res.json()


# ---------- hot-lead auto-trigger ----------


async def test_hot_lead_automatically_schedules_followup_but_cold_does_not(
    client: AsyncClient, admin_token: str
) -> None:
    headers = bearer(admin_token)
    hot = await _make_lead(client, admin_token, email="hot@example.com")
    assert hot["tier"] == "hot"

    cold = await _make_lead(
        client,
        admin_token,
        email="cold@example.com",
        phone="",
        preferred_city="",
        preferred_area="",
        preferred_type=None,
        listing_type=None,
        budget_min_bdt=None,
        budget_max_bdt=None,
        min_bedrooms=None,
        timeline="exploring",
        status="new",
    )
    assert cold["tier"] == "cold"

    hot_fups = (
        await client.get(FOLLOWUPS, headers=headers, params={"lead_id": hot["id"]})
    ).json()
    assert hot_fups["total"] == 1
    assert hot_fups["items"][0]["trigger"] == "hot_lead"
    assert hot_fups["items"][0]["status"] == "pending"

    cold_fups = (
        await client.get(FOLLOWUPS, headers=headers, params={"lead_id": cold["id"]})
    ).json()
    assert cold_fups["total"] == 0


# ---------- CRUD & auto-drafted copy ----------


async def test_create_followup_drafts_personalized_copy_with_property(
    client: AsyncClient, admin_token: str
) -> None:
    headers = bearer(admin_token)
    lead = await _make_lead(
        client,
        admin_token,
        email="buyer@bd.com",
        phone="",
        budget_min_bdt=None,
        budget_max_bdt=None,
        timeline="exploring",
        status="new",
    )
    prop = await _make_property(
        client, admin_token, slug="banani-flat", title="Banani 3-Bed Flat"
    )

    res = await client.post(
        FOLLOWUPS,
        headers=headers,
        json={"lead_id": lead["id"], "property_id": prop["id"]},
    )
    assert res.status_code == 201
    body = res.json()
    assert "Banani 3-Bed Flat" in body["subject"]
    assert "BDT 22,000,000" in body["message"]
    assert body["status"] == "pending"


async def test_create_followup_missing_lead_or_property_is_404(
    client: AsyncClient, admin_token: str
) -> None:
    headers = bearer(admin_token)
    lead = await _make_lead(client, admin_token)

    bad_lead = await client.post(
        FOLLOWUPS, headers=headers, json={"lead_id": str(uuid.uuid4())}
    )
    assert bad_lead.status_code == 404

    bad_prop = await client.post(
        FOLLOWUPS,
        headers=headers,
        json={"lead_id": lead["id"], "property_id": str(uuid.uuid4())},
    )
    assert bad_prop.status_code == 404


async def test_update_and_cancel_followup(
    client: AsyncClient, admin_token: str
) -> None:
    headers = bearer(admin_token)
    lead = await _make_lead(client, admin_token)
    created = (
        await client.post(
            FOLLOWUPS,
            headers=headers,
            json={"lead_id": lead["id"], "subject": "Initial Subject"},
        )
    ).json()

    updated = await client.patch(
        f"{FOLLOWUPS}/{created['id']}",
        headers=headers,
        json={"subject": "Updated Subject", "channel": "whatsapp"},
    )
    assert updated.status_code == 200
    assert updated.json()["subject"] == "Updated Subject"
    assert updated.json()["channel"] == "whatsapp"

    cancelled = await client.delete(f"{FOLLOWUPS}/{created['id']}", headers=headers)
    assert cancelled.status_code == 204
    fetched = (await client.get(f"{FOLLOWUPS}/{created['id']}", headers=headers)).json()
    assert fetched["status"] == "cancelled"


# ---------- send_now & SMTP failure handling ----------


async def test_send_now_dispatches_email_and_blocks_double_send(
    client: AsyncClient, admin_token: str, fake_email: FakeEmailSender
) -> None:
    headers = bearer(admin_token)
    lead = await _make_lead(client, admin_token, email="client@dhaka.bd")
    fup = (
        await client.post(
            FOLLOWUPS,
            headers=headers,
            json={
                "lead_id": lead["id"],
                "subject": "Site visit tomorrow",
                "message": "Confirming your 4 PM visit at Dhanmondi.",
            },
        )
    ).json()

    sent = await client.post(f"{FOLLOWUPS}/{fup['id']}/send", headers=headers)
    assert sent.status_code == 200
    body = sent.json()
    assert body["status"] == "sent"
    assert body["sent_at"] is not None
    assert len(fake_email.sent) == 1
    assert fake_email.sent[0]["to"] == "client@dhaka.bd"
    assert fake_email.sent[0]["subject"] == "Site visit tomorrow"

    # Second send is rejected with 400
    again = await client.post(f"{FOLLOWUPS}/{fup['id']}/send", headers=headers)
    assert again.status_code == 400


async def test_send_now_records_smtp_failure_cleanly(
    client: AsyncClient, admin_token: str
) -> None:
    failing = FakeEmailSender(fail_with=RuntimeError("SMTP connection refused"))
    app.dependency_overrides[get_email_sender] = lambda: failing
    try:
        headers = bearer(admin_token)
        lead = await _make_lead(client, admin_token)
        fup = (
            await client.post(FOLLOWUPS, headers=headers, json={"lead_id": lead["id"]})
        ).json()

        res = await client.post(f"{FOLLOWUPS}/{fup['id']}/send", headers=headers)
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "failed"
        assert "SMTP connection refused" in body["last_error"]
    finally:
        app.dependency_overrides.pop(get_email_sender, None)


# ---------- batch process-due ----------


async def test_process_due_only_dispatches_due_pending_followups(
    client: AsyncClient, admin_token: str, fake_email: FakeEmailSender
) -> None:
    headers = bearer(admin_token)
    # Create a cold lead so no auto-followup interferes with counts
    lead = await _make_lead(
        client,
        admin_token,
        email="batch@bd.com",
        phone="",
        preferred_city="",
        preferred_area="",
        preferred_type=None,
        listing_type=None,
        budget_min_bdt=None,
        budget_max_bdt=None,
        min_bedrooms=None,
        timeline="exploring",
        status="new",
    )
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    future = (datetime.now(UTC) + timedelta(days=2)).isoformat()

    due = (
        await client.post(
            FOLLOWUPS,
            headers=headers,
            json={"lead_id": lead["id"], "scheduled_at": past, "subject": "Due Now"},
        )
    ).json()
    await client.post(
        FOLLOWUPS,
        headers=headers,
        json={"lead_id": lead["id"], "scheduled_at": future, "subject": "Future"},
    )
    cancelled = (
        await client.post(
            FOLLOWUPS,
            headers=headers,
            json={"lead_id": lead["id"], "scheduled_at": past, "subject": "Cancelled"},
        )
    ).json()
    await client.delete(f"{FOLLOWUPS}/{cancelled['id']}", headers=headers)

    res = await client.post(f"{FOLLOWUPS}/process-due", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["processed"] == 1
    assert body["sent"] == 1
    assert body["failed"] == 0
    assert body["items"][0]["id"] == due["id"]
    assert len(fake_email.sent) == 1


# ---------- RBAC ----------


async def test_followups_require_admin(
    client: AsyncClient, user_token: str
) -> None:
    assert (await client.get(FOLLOWUPS)).status_code == 401
    assert (await client.post(f"{FOLLOWUPS}/process-due")).status_code == 401

    headers = bearer(user_token)
    assert (await client.get(FOLLOWUPS, headers=headers)).status_code == 403
    assert (
        await client.post(f"{FOLLOWUPS}/process-due", headers=headers)
    ).status_code == 403
