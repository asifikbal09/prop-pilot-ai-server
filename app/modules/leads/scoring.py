from decimal import Decimal

from app.modules.leads.models import Lead, LeadStatus, LeadTier, LeadTimeline
from app.modules.properties.models import Property, PropertyStatus

TIMELINE_POINTS = {
    LeadTimeline.IMMEDIATE: 25,
    LeadTimeline.WITHIN_3_MONTHS: 18,
    LeadTimeline.WITHIN_6_MONTHS: 10,
    LeadTimeline.EXPLORING: 5,
}

STATUS_POINTS = {
    LeadStatus.VISIT_SCHEDULED: 15,
    LeadStatus.CLOSED: 15,
    LeadStatus.QUALIFIED: 12,
    LeadStatus.CONTACTED: 8,
    LeadStatus.NEW: 5,
    LeadStatus.LOST: 0,
}

BUDGET_STRETCH_FACTOR = Decimal("1.10")


def tier_for_score(score: int) -> LeadTier:
    if score >= 70:
        return LeadTier.HOT
    if score >= 40:
        return LeadTier.WARM
    return LeadTier.COLD


def calculate_lead_score(lead: Lead) -> tuple[int, LeadTier]:
    """Return a deterministic (0-100 score, LeadTier) from lead signals."""
    score = 0

    # Contact completeness (max 20)
    if lead.email.strip():
        score += 10
    if lead.phone.strip():
        score += 10

    # Budget clarity (max 20)
    if lead.budget_max_bdt is not None:
        score += 15
    if lead.budget_min_bdt is not None:
        score += 5

    # Preference specificity (max 20)
    if lead.preferred_city.strip():
        score += 5
    if lead.preferred_area.strip():
        score += 5
    if lead.preferred_type is not None:
        score += 5
    if lead.listing_type is not None or lead.min_bedrooms is not None:
        score += 5

    # Urgency & pipeline stage (max 40)
    score += TIMELINE_POINTS[lead.timeline or LeadTimeline.EXPLORING]
    score += STATUS_POINTS[lead.status or LeadStatus.NEW]

    clamped = max(0, min(100, score))
    return clamped, tier_for_score(clamped)


def score_property_match(lead: Lead, prop: Property) -> tuple[int, list[str]]:
    """Score how well a single available property fits a lead's preferences."""
    earned = 0
    possible = 0
    reasons: list[str] = []

    if lead.listing_type is not None:
        possible += 20
        if prop.listing_type == lead.listing_type:
            earned += 20
            reasons.append(f"Matches listing type ({prop.listing_type.value})")

    if lead.budget_max_bdt is not None or lead.budget_min_bdt is not None:
        possible += 30
        above_min = (
            lead.budget_min_bdt is None or prop.price_bdt >= lead.budget_min_bdt
        )
        below_max = (
            lead.budget_max_bdt is None or prop.price_bdt <= lead.budget_max_bdt
        )
        if above_min and below_max:
            earned += 30
            reasons.append("Within budget")
        elif (
            above_min
            and lead.budget_max_bdt is not None
            and prop.price_bdt <= lead.budget_max_bdt * BUDGET_STRETCH_FACTOR
        ):
            earned += 18
            reasons.append("Slightly above budget (within 10%)")

    if lead.preferred_city.strip():
        possible += 10
        if prop.city.strip().lower() == lead.preferred_city.strip().lower():
            earned += 10
            reasons.append(f"Located in {prop.city}")

    if lead.preferred_area.strip():
        possible += 15
        wanted_area = lead.preferred_area.strip().lower()
        prop_area = prop.area.strip().lower()
        if wanted_area in prop_area or prop_area in wanted_area:
            earned += 15
            reasons.append(f"Matches preferred area ({prop.area})")

    if lead.preferred_type is not None:
        possible += 15
        if prop.property_type == lead.preferred_type:
            earned += 15
            reasons.append(f"Matches property type ({prop.property_type.value})")

    if lead.min_bedrooms is not None:
        possible += 10
        if prop.bedrooms >= lead.min_bedrooms:
            earned += 10
            reasons.append(f"Has {prop.bedrooms} bedrooms (min {lead.min_bedrooms})")

    if possible == 0:
        return 50, ["Available listing (no specific buyer filters set)"]

    normalized = round((earned / possible) * 100)
    return normalized, reasons


def rank_property_matches(
    lead: Lead, properties: list[Property], limit: int = 5
) -> list[tuple[Property, int, list[str]]]:
    """Return top available properties ranked by match score."""
    ranked: list[tuple[Property, int, list[str]]] = []
    for prop in properties:
        if not prop.is_active or prop.status != PropertyStatus.AVAILABLE:
            continue
        if lead.listing_type is not None and prop.listing_type != lead.listing_type:
            continue
        match_score, reasons = score_property_match(lead, prop)
        if match_score > 0:
            ranked.append((prop, match_score, reasons))

    ranked.sort(key=lambda item: (-item[1], item[0].price_bdt))
    return ranked[:limit]
