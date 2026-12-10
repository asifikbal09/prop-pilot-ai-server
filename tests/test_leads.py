import uuid
from collections.abc import Awaitable, Callable
from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.modules.leads.models import Lead, LeadStatus, LeadTier, LeadTimeline
from app.modules.leads.scoring import calculate_lead_score
from app.modules.properties.models import ListingType, PropertyType
from tests.conftest import bearer
from tests.test_properties import PROPERTIES, sample_property

LEADS = "/api/v1/leads"


def sample_lead(**overrides) -> dict:
    base = {
        "full_name": "Tanvir Ahmed",
        "email": "tanvir@example.com",
        "phone": "+8801711223344",
        "listing_type": "sale",
        "preferred_type": "apartment",
        "preferred_city": "Dhaka",
        "preferred_area": "Dhanmondi",
        "budget_min_bdt": "18000000.00",
        "budget_max_bdt": "25000000.00",
        "min_bedrooms": 3,
        "timeline": "immediate",
        "source": "web",
        "status": "qualified",
        "notes": "Ready buyer with bank pre-approval.",
    }
    base.update(overrides)
    return base


@pytest.fixture
def create_lead(
    client: AsyncClient, admin_token: str
) -> Callable[..., Awaitable[dict]]:
    async def _create(**overrides) -> dict:
        res = await client.post(
            LEADS,
            headers=bearer(admin_token),
            json=sample_lead(**overrides),
        )
        assert res.status_code == 201, res.text
        return res.json()

    return _create


@pytest.fixture
def seed_property(
    client: AsyncClient, admin_token: str
) -> Callable[..., Awaitable[dict]]:
    async def _create(**overrides) -> dict:
        res = await client.post(
            PROPERTIES,
            headers=bearer(admin_token),
            json=sample_property(**overrides),
        )
        assert res.status_code == 201, res.text
        return res.json()

    return _create


# ---------- pure scoring unit tests ----------


def test_lead_scoring_tiers_hot_warm_cold() -> None:
    hot_lead = Lead(
        full_name="Hot Buyer",
        email="hot@example.com",
        phone="+8801711000000",
        listing_type=ListingType.SALE,
        preferred_type=PropertyType.APARTMENT,
        preferred_city="Dhaka",
        preferred_area="Dhanmondi",
        budget_min_bdt=Decimal("15000000"),
        budget_max_bdt=Decimal("25000000"),
        min_bedrooms=3,
        timeline=LeadTimeline.IMMEDIATE,
        status=LeadStatus.VISIT_SCHEDULED,
    )
    hot_score, hot_tier = calculate_lead_score(hot_lead)
    assert hot_score == 100
    assert hot_tier == LeadTier.HOT

    warm_lead = Lead(
        full_name="Warm Buyer",
        email="warm@example.com",
        phone="",
        preferred_city="Dhaka",
        preferred_area="",
        budget_max_bdt=Decimal("15000000"),
        timeline=LeadTimeline.WITHIN_3_MONTHS,
        status=LeadStatus.CONTACTED,
    )
    warm_score, warm_tier = calculate_lead_score(warm_lead)
    assert 40 <= warm_score < 70
    assert warm_tier == LeadTier.WARM

    cold_lead = Lead(
        full_name="Cold Browser",
        email="cold@example.com",
        phone="",
        preferred_city="",
        preferred_area="",
        timeline=LeadTimeline.EXPLORING,
        status=LeadStatus.NEW,
    )
    cold_score, cold_tier = calculate_lead_score(cold_lead)
    assert cold_score < 40
    assert cold_tier == LeadTier.COLD


# ---------- admin CRUD & RBAC ----------


async def test_admin_create_lead_auto_scores_and_normalizes_email(
    client: AsyncClient, admin_token: str
) -> None:
    res = await client.post(
        LEADS,
        headers=bearer(admin_token),
        json=sample_lead(email="Tanvir@Example.COM"),
    )
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "tanvir@example.com"
    assert body["score"] >= 70
    assert body["tier"] == "hot"


async def test_admin_update_lead_recomputes_score_and_validates_budget(
    client: AsyncClient, admin_token: str, create_lead
) -> None:
    lead = await create_lead(
        phone="",
        budget_min_bdt=None,
        budget_max_bdt=None,
        preferred_city="",
        preferred_area="",
        preferred_type=None,
        listing_type=None,
        min_bedrooms=None,
        timeline="exploring",
        status="new",
    )
    assert lead["tier"] == "cold"

    updated = await client.patch(
        f"{LEADS}/{lead['id']}",
        headers=bearer(admin_token),
        json={
            "phone": "+8801711000000",
            "budget_max_bdt": "20000000.00",
            "preferred_city": "Dhaka",
            "preferred_area": "Uttara",
            "timeline": "immediate",
            "status": "visit_scheduled",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["tier"] == "hot"
    assert updated.json()["score"] > lead["score"]

    # Partial update making budget_min > existing budget_max -> 400
    bad_budget = await client.patch(
        f"{LEADS}/{lead['id']}",
        headers=bearer(admin_token),
        json={"budget_min_bdt": "30000000.00"},
    )
    assert bad_budget.status_code == 400


async def test_admin_archive_lead_and_404(
    client: AsyncClient, admin_token: str, create_lead
) -> None:
    lead = await create_lead()
    res = await client.delete(f"{LEADS}/{lead['id']}", headers=bearer(admin_token))
    assert res.status_code == 204
    assert (
        await client.get(f"{LEADS}/{lead['id']}", headers=bearer(admin_token))
    ).status_code == 404
    assert (
        await client.get(f"{LEADS}/{uuid.uuid4()}", headers=bearer(admin_token))
    ).status_code == 404


async def test_lead_admin_endpoints_block_unauth_and_regular_user(
    client: AsyncClient, user_token: str, create_lead
) -> None:
    lead = await create_lead()
    lid = lead["id"]

    # Unauthenticated -> 401
    assert (await client.get(LEADS)).status_code == 401
    assert (await client.post(LEADS, json=sample_lead())).status_code == 401
    assert (await client.get(f"{LEADS}/{lid}")).status_code == 401
    assert (await client.patch(f"{LEADS}/{lid}", json={"notes": "x"})).status_code == 401
    assert (await client.delete(f"{LEADS}/{lid}")).status_code == 401
    assert (await client.get(f"{LEADS}/{lid}/matches")).status_code == 401

    # Regular user -> 403
    headers = bearer(user_token)
    assert (await client.get(LEADS, headers=headers)).status_code == 403
    assert (await client.post(LEADS, headers=headers, json=sample_lead())).status_code == 403
    assert (await client.get(f"{LEADS}/{lid}", headers=headers)).status_code == 403
    assert (
        await client.patch(f"{LEADS}/{lid}", headers=headers, json={"notes": "x"})
    ).status_code == 403
    assert (await client.delete(f"{LEADS}/{lid}", headers=headers)).status_code == 403
    assert (await client.get(f"{LEADS}/{lid}/matches", headers=headers)).status_code == 403


async def test_admin_list_leads_search_filters_and_pagination(
    client: AsyncClient, admin_token: str, create_lead
) -> None:
    await create_lead(
        full_name="Hot Dhanmondi Buyer",
        email="hot@bd.com",
        preferred_city="Dhaka",
        status="visit_scheduled",
        timeline="immediate",
    )
    await create_lead(
        full_name="Cold Sylhet Browser",
        email="cold@bd.com",
        phone="",
        preferred_city="Sylhet",
        preferred_area="",
        budget_min_bdt=None,
        budget_max_bdt=None,
        preferred_type=None,
        listing_type=None,
        min_bedrooms=None,
        status="new",
        timeline="exploring",
        source="referral",
    )

    headers = bearer(admin_token)
    hot_only = (await client.get(LEADS, headers=headers, params={"tier": "hot"})).json()
    assert hot_only["total"] == 1
    assert hot_only["items"][0]["email"] == "hot@bd.com"

    by_search = (await client.get(LEADS, headers=headers, params={"q": "Sylhet"})).json()
    assert [i["email"] for i in by_search["items"]] == ["cold@bd.com"]

    by_source = (
        await client.get(LEADS, headers=headers, params={"source": "referral"})
    ).json()
    assert [i["email"] for i in by_source["items"]] == ["cold@bd.com"]

    page1 = (
        await client.get(LEADS, headers=headers, params={"page": 1, "page_size": 1})
    ).json()
    assert page1["total"] == 2
    assert len(page1["items"]) == 1
    assert page1["items"][0]["tier"] == "hot"  # default sort is score_desc


# ---------- buyer inquiry & /me endpoints ----------


async def test_user_inquiry_me_and_cross_user_isolation(
    client: AsyncClient, user_token: str, register, login, seed_property
) -> None:
    await seed_property(
        slug="dhanmondi-match",
        city="Dhaka",
        area="Dhanmondi",
        listing_type="sale",
        property_type="apartment",
        price_bdt="22000000.00",
        bedrooms=3,
    )

    res = await client.post(
        f"{LEADS}/inquiry",
        headers=bearer(user_token),
        json={
            "phone": "+8801711998877",
            "listing_type": "sale",
            "preferred_type": "apartment",
            "preferred_city": "Dhaka",
            "preferred_area": "Dhanmondi",
            "budget_max_bdt": "25000000.00",
            "min_bedrooms": 3,
            "timeline": "immediate",
        },
    )
    assert res.status_code == 201
    inquiry = res.json()
    assert inquiry["email"] == "buyer@example.com"
    assert inquiry["tier"] == "hot"

    my_leads = (await client.get(f"{LEADS}/me", headers=bearer(user_token))).json()
    assert len(my_leads) == 1
    assert my_leads[0]["id"] == inquiry["id"]

    matches_res = await client.get(
        f"{LEADS}/me/{inquiry['id']}/matches", headers=bearer(user_token)
    )
    assert matches_res.status_code == 200
    assert matches_res.json()["matches"][0]["property"]["slug"] == "dhanmondi-match"
    assert matches_res.json()["matches"][0]["match_score"] == 100

    # Another user cannot view this user's matches -> 403
    await register(email="other@example.com", full_name="Other Buyer")
    other_token = await login(email="other@example.com")
    forbidden = await client.get(
        f"{LEADS}/me/{inquiry['id']}/matches", headers=bearer(other_token)
    )
    assert forbidden.status_code == 403


# ---------- property matching ranking ----------


async def test_property_matching_ranks_best_fit_and_excludes_unavailable(
    client: AsyncClient, admin_token: str, create_lead, seed_property
) -> None:
    lead = await create_lead(
        listing_type="sale",
        preferred_type="apartment",
        preferred_city="Dhaka",
        preferred_area="Dhanmondi",
        budget_min_bdt="18000000.00",
        budget_max_bdt="25000000.00",
        min_bedrooms=3,
    )

    # Exact fit -> 100
    await seed_property(
        slug="exact-fit",
        city="Dhaka",
        area="Dhanmondi",
        listing_type="sale",
        property_type="apartment",
        price_bdt="23000000.00",
        bedrooms=3,
    )
    # Partial fit (different area, slightly over budget by 8%)
    await seed_property(
        slug="partial-fit",
        city="Dhaka",
        area="Uttara",
        listing_type="sale",
        property_type="apartment",
        price_bdt="27000000.00",
        bedrooms=3,
    )
    # Wrong listing type (rent) -> excluded
    await seed_property(
        slug="wrong-listing-type",
        city="Dhaka",
        area="Dhanmondi",
        listing_type="rent",
        property_type="apartment",
        price_bdt="50000.00",
        bedrooms=3,
    )
    # Sold property -> excluded
    await seed_property(
        slug="already-sold",
        city="Dhaka",
        area="Dhanmondi",
        listing_type="sale",
        property_type="apartment",
        price_bdt="22000000.00",
        bedrooms=3,
        status="sold",
    )

    res = await client.get(
        f"{LEADS}/{lead['id']}/matches", headers=bearer(admin_token)
    )
    assert res.status_code == 200
    body = res.json()
    slugs = [m["property"]["slug"] for m in body["matches"]]
    assert slugs == ["exact-fit", "partial-fit"]
    assert body["matches"][0]["match_score"] == 100
    assert body["matches"][0]["match_score"] > body["matches"][1]["match_score"]
    assert "Within budget" in body["matches"][0]["reasons"]


async def test_invalid_budget_range_on_create_is_422(
    client: AsyncClient, admin_token: str
) -> None:
    res = await client.post(
        LEADS,
        headers=bearer(admin_token),
        json=sample_lead(budget_min_bdt="30000000.00", budget_max_bdt="10000000.00"),
    )
    assert res.status_code == 422
