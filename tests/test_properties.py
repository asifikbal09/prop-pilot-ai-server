from collections.abc import Awaitable, Callable

import pytest
from httpx import AsyncClient

from tests.conftest import bearer

PROPERTIES = "/api/v1/properties"


def sample_property(**overrides) -> dict:
    base = {
        "slug": "dhanmondi-3bed-flat",
        "title": "Dhanmondi 3-Bedroom Family Flat",
        "description": "Sunny south-facing flat near Satmasjid Road.",
        "property_type": "apartment",
        "listing_type": "sale",
        "price_bdt": "22000000.00",
        "area": "Dhanmondi",
        "city": "Dhaka",
        "address": "Road 9/A, Dhanmondi, Dhaka",
        "bedrooms": 3,
        "bathrooms": 3,
        "area_sqft": 1800,
        "amenities": ["lift", "parking", "generator"],
        "image_urls": ["https://example.com/flat.jpg"],
        "extra_details": {"floor": 5, "facing": "South"},
        "status": "available",
    }
    base.update(overrides)
    return base


@pytest.fixture
def create_property(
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


# ---------- create & RBAC ----------


async def test_admin_can_create_property(client: AsyncClient, admin_token: str) -> None:
    res = await client.post(
        PROPERTIES,
        headers=bearer(admin_token),
        json=sample_property(),
    )
    assert res.status_code == 201
    body = res.json()
    assert body["slug"] == "dhanmondi-3bed-flat"
    assert body["price_bdt"] == "22000000.00"
    assert body["city"] == "Dhaka"
    assert body["is_active"] is True


async def test_duplicate_slug_is_409(
    client: AsyncClient, admin_token: str, create_property
) -> None:
    await create_property(slug="dup-slug")
    res = await client.post(
        PROPERTIES,
        headers=bearer(admin_token),
        json=sample_property(slug="dup-slug"),
    )
    assert res.status_code == 409


@pytest.mark.parametrize(
    "overrides",
    [
        {"slug": "Bad Slug!"},
        {"price_bdt": "0"},
        {"price_bdt": "-100"},
        {"area_sqft": 0},
        {"bedrooms": -1},
        {"property_type": "castle"},
        {"listing_type": "lease"},
    ],
)
async def test_create_validation_is_422(
    client: AsyncClient, admin_token: str, overrides: dict
) -> None:
    res = await client.post(
        PROPERTIES,
        headers=bearer(admin_token),
        json=sample_property(**overrides),
    )
    assert res.status_code == 422


async def test_unauthenticated_cannot_write_properties(
    client: AsyncClient, create_property
) -> None:
    await create_property(slug="protected-prop")
    assert (await client.post(PROPERTIES, json=sample_property(slug="x-1"))).status_code == 401
    assert (
        await client.patch(f"{PROPERTIES}/protected-prop", json={"title": "Updated"})
    ).status_code == 401
    assert (await client.delete(f"{PROPERTIES}/protected-prop")).status_code == 401


async def test_regular_user_cannot_write_properties(
    client: AsyncClient, user_token: str, create_property
) -> None:
    await create_property(slug="admin-only-prop")
    headers = bearer(user_token)
    assert (
        await client.post(PROPERTIES, headers=headers, json=sample_property(slug="x-2"))
    ).status_code == 403
    assert (
        await client.patch(
            f"{PROPERTIES}/admin-only-prop", headers=headers, json={"title": "Hacked"}
        )
    ).status_code == 403
    assert (
        await client.delete(f"{PROPERTIES}/admin-only-prop", headers=headers)
    ).status_code == 403


# ---------- get, update, archive ----------


async def test_get_property_by_slug_and_404(
    client: AsyncClient, create_property
) -> None:
    created = await create_property(slug="gulshan-flat")
    res = await client.get(f"{PROPERTIES}/gulshan-flat")
    assert res.status_code == 200
    assert res.json()["id"] == created["id"]

    missing = await client.get(f"{PROPERTIES}/does-not-exist")
    assert missing.status_code == 404


async def test_admin_can_update_property(
    client: AsyncClient, admin_token: str, create_property
) -> None:
    await create_property(slug="uttara-flat", price_bdt="13000000.00")
    res = await client.patch(
        f"{PROPERTIES}/uttara-flat",
        headers=bearer(admin_token),
        json={"price_bdt": "14500000.00", "status": "reserved"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["price_bdt"] == "14500000.00"
    assert body["status"] == "reserved"
    assert body["title"] == "Dhanmondi 3-Bedroom Family Flat"


async def test_update_missing_property_is_404(
    client: AsyncClient, admin_token: str
) -> None:
    res = await client.patch(
        f"{PROPERTIES}/missing-slug",
        headers=bearer(admin_token),
        json={"title": "New Title"},
    )
    assert res.status_code == 404


async def test_admin_archive_hides_property_and_blocks_slug_reuse(
    client: AsyncClient, admin_token: str, create_property
) -> None:
    await create_property(slug="archive-me")
    res = await client.delete(f"{PROPERTIES}/archive-me", headers=bearer(admin_token))
    assert res.status_code == 204

    assert (await client.get(f"{PROPERTIES}/archive-me")).status_code == 404
    listing = (await client.get(PROPERTIES)).json()
    assert listing["total"] == 0

    reuse = await client.post(
        PROPERTIES,
        headers=bearer(admin_token),
        json=sample_property(slug="archive-me"),
    )
    assert reuse.status_code == 409


# ---------- list, search, filter, sort, pagination ----------


async def test_list_search_filters_sort_and_pagination(
    client: AsyncClient, create_property
) -> None:
    await create_property(
        slug="dhaka-sale-3bed",
        title="Gulshan Luxury Apartment",
        city="Dhaka",
        area="Gulshan-2",
        property_type="apartment",
        listing_type="sale",
        price_bdt="45000000.00",
        bedrooms=3,
        area_sqft=2800,
    )
    await create_property(
        slug="dhaka-rent-2bed",
        title="Mirpur Metro Rental Flat",
        city="Dhaka",
        area="Mirpur",
        property_type="apartment",
        listing_type="rent",
        price_bdt="28000.00",
        bedrooms=2,
        area_sqft=1100,
    )
    await create_property(
        slug="sylhet-house-4bed",
        title="Zindabazar Family House",
        city="Sylhet",
        area="Zindabazar",
        property_type="house",
        listing_type="sale",
        price_bdt="30000000.00",
        bedrooms=4,
        area_sqft=3200,
        status="reserved",
    )

    # Search q
    q_res = (await client.get(PROPERTIES, params={"q": "Metro"})).json()
    assert [i["slug"] for i in q_res["items"]] == ["dhaka-rent-2bed"]

    # City + listing_type
    city_res = (
        await client.get(PROPERTIES, params={"city": "dhaka", "listing_type": "sale"})
    ).json()
    assert [i["slug"] for i in city_res["items"]] == ["dhaka-sale-3bed"]

    # Area + property_type + status
    syl_res = (
        await client.get(
            PROPERTIES,
            params={"area": "Zinda", "property_type": "house", "status": "reserved"},
        )
    ).json()
    assert [i["slug"] for i in syl_res["items"]] == ["sylhet-house-4bed"]

    # Price range + min_bedrooms
    range_res = (
        await client.get(
            PROPERTIES,
            params={
                "min_price": "20000000",
                "max_price": "50000000",
                "min_bedrooms": 3,
                "sort": "price_asc",
            },
        )
    ).json()
    assert [i["slug"] for i in range_res["items"]] == [
        "sylhet-house-4bed",
        "dhaka-sale-3bed",
    ]

    # Pagination
    page1 = (
        await client.get(PROPERTIES, params={"sort": "area_desc", "page": 1, "page_size": 2})
    ).json()
    page2 = (
        await client.get(PROPERTIES, params={"sort": "area_desc", "page": 2, "page_size": 2})
    ).json()
    assert page1["total"] == 3
    assert [i["slug"] for i in page1["items"]] == ["sylhet-house-4bed", "dhaka-sale-3bed"]
    assert [i["slug"] for i in page2["items"]] == ["dhaka-rent-2bed"]


async def test_invalid_price_range_filter_is_422(client: AsyncClient) -> None:
    res = await client.get(
        PROPERTIES, params={"min_price": "50000000", "max_price": "10000000"}
    )
    assert res.status_code == 422
