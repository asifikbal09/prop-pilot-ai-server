import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

import httpx
from pydantic import ValidationError

from app.core.exceptions.errors import AppError
from app.integrations.llm.base import ToolSpec
from app.modules.followups.models import FollowUpChannel, FollowUpTrigger
from app.modules.followups.schemas import FollowUpCreate
from app.modules.followups.services import FollowUpService
from app.modules.knowledge.schemas import SearchMode, Source
from app.modules.knowledge.services import KnowledgeService
from app.modules.leads.models import Lead, LeadSource, LeadStatus, LeadTimeline
from app.modules.leads.schemas import LeadCreate
from app.modules.leads.scoring import rank_property_matches
from app.modules.leads.services import LeadService
from app.modules.properties.models import ListingType, PropertyStatus, PropertyType
from app.modules.properties.schemas import PropertyFilters, PropertyRead
from app.modules.properties.services import PropertyService


@dataclass
class ToolServices:
    """Services injected into AI & MCP tool execution."""

    properties: PropertyService
    leads: LeadService
    followups: FollowUpService
    knowledge: KnowledgeService
    user_id: uuid.UUID | None = None


SEARCH_PROPERTIES = ToolSpec(
    name="search_properties",
    description=(
        "Search PropPilot AI's live property database. Returns up to 10 matching listings "
        "with slug, title, area, city, price in BDT, bedrooms, and availability."
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Short keyword such as 'metro', 'lakeview', or 'duplex'.",
            },
            "city": {"type": "string", "description": "City name, e.g. 'Dhaka', 'Chattogram', 'Sylhet'."},
            "area": {"type": "string", "description": "Neighborhood/area, e.g. 'Dhanmondi', 'Gulshan', 'Uttara'."},
            "property_type": {
                "type": "string",
                "enum": [t.value for t in PropertyType],
            },
            "listing_type": {
                "type": "string",
                "enum": [t.value for t in ListingType],
            },
            "max_price": {
                "type": "number",
                "description": "Maximum budget in BDT.",
            },
            "min_bedrooms": {
                "type": "integer",
                "description": "Minimum number of bedrooms.",
            },
        },
    },
)

GET_PROPERTY_DETAILS = ToolSpec(
    name="get_property_details",
    description=(
        "Get full details of one property (description, address, BDT price, sq ft, bedrooms, "
        "bathrooms, amenities, status) by its slug."
    ),
    parameters={
        "type": "object",
        "properties": {"slug": {"type": "string"}},
        "required": ["slug"],
    },
)

COMPARE_PROPERTIES = ToolSpec(
    name="compare_properties",
    description=(
        "Compare 2 to 4 properties side by side (BDT price, location, sq ft, bedrooms, "
        "amenities, status). Use slugs returned by search_properties or match_properties."
    ),
    parameters={
        "type": "object",
        "properties": {
            "slugs": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 2,
                "maxItems": 4,
            }
        },
        "required": ["slugs"],
    },
)

MATCH_PROPERTIES = ToolSpec(
    name="match_properties",
    description=(
        "Rank the best available properties for a buyer's preferences (budget in BDT, city, "
        "area, property type, listing type, bedrooms) with a 0-100 match score and reasons."
    ),
    parameters={
        "type": "object",
        "properties": {
            "listing_type": {"type": "string", "enum": [t.value for t in ListingType]},
            "preferred_type": {"type": "string", "enum": [t.value for t in PropertyType]},
            "preferred_city": {"type": "string"},
            "preferred_area": {"type": "string"},
            "budget_min_bdt": {"type": "number"},
            "budget_max_bdt": {"type": "number"},
            "min_bedrooms": {"type": "integer"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 10},
        },
    },
)

CAPTURE_LEAD = ToolSpec(
    name="capture_lead",
    description=(
        "Save a prospective buyer or renter as a lead in the CRM, automatically calculating "
        "their 0-100 lead score, tier (cold/warm/hot), and scheduling a hot-lead follow-up."
    ),
    parameters={
        "type": "object",
        "properties": {
            "full_name": {"type": "string"},
            "email": {"type": "string"},
            "phone": {"type": "string"},
            "listing_type": {"type": "string", "enum": [t.value for t in ListingType]},
            "preferred_type": {"type": "string", "enum": [t.value for t in PropertyType]},
            "preferred_city": {"type": "string"},
            "preferred_area": {"type": "string"},
            "budget_max_bdt": {"type": "number"},
            "min_bedrooms": {"type": "integer"},
            "timeline": {"type": "string", "enum": [t.value for t in LeadTimeline]},
            "notes": {"type": "string"},
        },
        "required": ["full_name", "email"],
    },
)

SCHEDULE_FOLLOWUP = ToolSpec(
    name="schedule_followup",
    description=(
        "Schedule a follow-up (email, phone, whatsapp, or site_visit) for an existing lead. "
        "Optionally link a property by its slug."
    ),
    parameters={
        "type": "object",
        "properties": {
            "lead_id": {"type": "string", "description": "UUID of the lead."},
            "property_slug": {"type": "string", "description": "Optional property slug."},
            "channel": {"type": "string", "enum": [c.value for c in FollowUpChannel]},
            "scheduled_at": {
                "type": "string",
                "description": "Optional ISO-8601 datetime (UTC). Defaults to now.",
            },
            "subject": {"type": "string"},
            "message": {"type": "string"},
        },
        "required": ["lead_id"],
    },
)

SEARCH_KNOWLEDGE_BASE = ToolSpec(
    name="search_knowledge_base",
    description=(
        "Search PropPilot AI's Bangladesh real-estate knowledge base (buying process, RAJUK/CDA "
        "verification, registration/mutation fees, home loans/EMI, rentals, brokerage policy, "
        "and neighborhood guides). Returns up to 3 relevant sections."
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Short question in English, e.g. 'home loan EMI requirements in Bangladesh'.",
            },
            "source": {"type": "string", "enum": [s.value for s in Source]},
        },
        "required": ["query"],
    },
)

TOOLS = [
    SEARCH_PROPERTIES,
    GET_PROPERTY_DETAILS,
    COMPARE_PROPERTIES,
    MATCH_PROPERTIES,
    CAPTURE_LEAD,
    SCHEDULE_FOLLOWUP,
    SEARCH_KNOWLEDGE_BASE,
]


def _property_summary(p: PropertyRead) -> dict[str, Any]:
    return {
        "slug": p.slug,
        "title": p.title,
        "property_type": p.property_type.value,
        "listing_type": p.listing_type.value,
        "area": p.area,
        "city": p.city,
        "price_bdt": str(p.price_bdt),
        "bedrooms": p.bedrooms,
        "area_sqft": p.area_sqft,
        "status": p.status.value,
    }


async def execute_tool(
    services: ToolServices, name: str, args: dict[str, Any]
) -> dict[str, Any]:
    """Execute one named tool against real database-backed services."""
    try:
        if name == "search_properties":
            filters = PropertyFilters(
                q=args.get("query") or None,
                city=args.get("city") or None,
                area=args.get("area") or None,
                property_type=args.get("property_type"),
                listing_type=args.get("listing_type"),
                max_price=args.get("max_price"),
                min_bedrooms=args.get("min_bedrooms"),
                status=PropertyStatus.AVAILABLE,
                page_size=10,
            )
            page = await services.properties.list_properties(filters)
            return {
                "total": page.total,
                "properties": [_property_summary(p) for p in page.items],
            }

        if name == "get_property_details":
            prop = await services.properties.get_property(args["slug"])
            return prop.model_dump(mode="json", exclude={"id", "is_active"})

        if name == "compare_properties":
            slugs = list(dict.fromkeys(args["slugs"]))
            if not 2 <= len(slugs) <= 4:
                return {"error": "Provide between 2 and 4 distinct property slugs."}
            compared = [await services.properties.get_property(s) for s in slugs]
            return {
                "properties": [
                    {
                        **_property_summary(p),
                        "bathrooms": p.bathrooms,
                        "amenities": p.amenities,
                        "extra_details": p.extra_details,
                    }
                    for p in compared
                ]
            }

        if name == "match_properties":
            probe_lead = Lead(
                full_name="Prospect",
                email="prospect@local",
                listing_type=ListingType(args["listing_type"])
                if args.get("listing_type")
                else None,
                preferred_type=PropertyType(args["preferred_type"])
                if args.get("preferred_type")
                else None,
                preferred_city=args.get("preferred_city", ""),
                preferred_area=args.get("preferred_area", ""),
                budget_min_bdt=Decimal(str(args["budget_min_bdt"]))
                if args.get("budget_min_bdt") is not None
                else None,
                budget_max_bdt=Decimal(str(args["budget_max_bdt"]))
                if args.get("budget_max_bdt") is not None
                else None,
                min_bedrooms=args.get("min_bedrooms"),
                timeline=LeadTimeline.EXPLORING,
                status=LeadStatus.NEW,
            )
            active = await services.properties.repo.list_active()
            limit = int(args.get("limit", 5))
            ranked = rank_property_matches(probe_lead, active, limit=limit)
            return {
                "matches": [
                    {
                        **_property_summary(PropertyRead.model_validate(prop)),
                        "match_score": score,
                        "reasons": reasons,
                    }
                    for prop, score, reasons in ranked
                ]
            }

        if name == "capture_lead":
            lead_data = LeadCreate(
                full_name=args["full_name"],
                email=args["email"],
                phone=args.get("phone", ""),
                listing_type=args.get("listing_type"),
                preferred_type=args.get("preferred_type"),
                preferred_city=args.get("preferred_city", ""),
                preferred_area=args.get("preferred_area", ""),
                budget_max_bdt=args.get("budget_max_bdt"),
                min_bedrooms=args.get("min_bedrooms"),
                timeline=args.get("timeline", LeadTimeline.EXPLORING),
                notes=args.get("notes", ""),
                source=LeadSource.AI_CHAT,
            )
            lead = await services.leads.create_lead(lead_data, user_id=services.user_id)
            return {
                "lead_id": str(lead.id),
                "full_name": lead.full_name,
                "email": lead.email,
                "score": lead.score,
                "tier": lead.tier.value,
                "status": lead.status.value,
            }

        if name == "schedule_followup":
            property_id: uuid.UUID | None = None
            if args.get("property_slug"):
                prop = await services.properties.get_property(args["property_slug"])
                property_id = prop.id
            scheduled_at = (
                datetime.fromisoformat(args["scheduled_at"])
                if args.get("scheduled_at")
                else None
            )
            followup = await services.followups.create_followup(
                FollowUpCreate(
                    lead_id=uuid.UUID(args["lead_id"]),
                    property_id=property_id,
                    channel=args.get("channel", FollowUpChannel.EMAIL),
                    trigger=FollowUpTrigger.AI_ASSISTANT,
                    scheduled_at=scheduled_at,
                    subject=args.get("subject"),
                    message=args.get("message"),
                )
            )
            return {
                "followup_id": str(followup.id),
                "lead_id": str(followup.lead_id),
                "channel": followup.channel.value,
                "status": followup.status.value,
                "scheduled_at": followup.scheduled_at.isoformat(),
                "subject": followup.subject,
            }

        if name == "search_knowledge_base":
            source = Source(args["source"]) if args.get("source") else None
            hits = await services.knowledge.search(
                args["query"], SearchMode.HYBRID, source, limit=3
            )
            return {
                "found": len(hits) > 0,
                "sections": [
                    {
                        "source": h.source,
                        "title": h.title,
                        "content": h.content,
                        "score": h.score,
                    }
                    for h in hits
                ],
            }

        return {"error": f"Unknown tool: {name}"}
    except (AppError, ValidationError, KeyError, ValueError, httpx.HTTPError) as exc:
        return {"error": str(exc)}
