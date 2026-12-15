"""Cargo compatibility matrix for PTL co-loading.

Based on the LoadSaathi blueprint commodity compatibility matrix.
Each pair is classified as ALLOWED, CONDITIONAL, or STRICTLY BLOCKED.

The engine never invents data — it only filters candidates returned by the
matching engine based on the declared goods category of the shipment and
the commodity category of the candidate trip/shipment.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

# Canonical commodity categories (matches demo_data.goods keywords)
COMMODITY_CATEGORIES = {
    "steel": "HEAVY_STEEL_METALLURGICAL",
    "cement": "HEAVY_STEEL_METALLURGICAL",
    "coal": "HEAVY_STEEL_METALLURGICAL",
    "iron": "HEAVY_STEEL_METALLURGICAL",
    "iron ore": "HEAVY_STEEL_METALLURGICAL",
    "industrial": "HEAVY_STEEL_METALLURGICAL",
    "machinery": "HEAVY_STEEL_METALLURGICAL",
    "pipe": "HEAVY_STEEL_METALLURGICAL",
    "tmt": "HEAVY_STEEL_METALLURGICAL",
    "rebars": "HEAVY_STEEL_METALLURGICAL",
    "rebar": "HEAVY_STEEL_METALLURGICAL",
    "ceramic": "FRAGILE_CERAMICS_GLASS",
    "ceramics": "FRAGILE_CERAMICS_GLASS",
    "glass": "FRAGILE_CERAMICS_GLASS",
    "chemical": "HAZARDOUS_CHEMICALS_OILS",
    "chemicals": "HAZARDOUS_CHEMICALS_OILS",
    "oil": "HAZARDOUS_CHEMICALS_OILS",
    "oils": "HAZARDOUS_CHEMICALS_OILS",
    "fmcg": "PACKAGED_FMCG_FOOD_GRAINS",
    "food grain": "PACKAGED_FMCG_FOOD_GRAINS",
    "food grains": "PACKAGED_FMCG_FOOD_GRAINS",
    "rice": "PACKAGED_FMCG_FOOD_GRAINS",
    "wheat": "PACKAGED_FMCG_FOOD_GRAINS",
    "grain": "PACKAGED_FMCG_FOOD_GRAINS",
    "textile": "PACKAGED_FMCG_FOOD_GRAINS",
    "paper": "PACKAGED_FMCG_FOOD_GRAINS",
    "fertilizer": "HAZARDOUS_CHEMICALS_OILS",
    "brick": "HEAVY_STEEL_METALLURGICAL",
    "stone": "HEAVY_STEEL_METALLURGICAL",
    "sand": "PACKAGED_FMCG_FOOD_GRAINS",
    "food": "PACKAGED_FMCG_FOOD_GRAINS",
    "electronics": "HIGH_VALUE_ELECTRONICS",
    "electronic": "HIGH_VALUE_ELECTRONICS",
}

# Compatibility matrix: (primary, secondary) -> (status, note)
# Status: ALLOWED, CONDITIONAL, STRICTLY BLOCKED
COMPATIBILITY_MATRIX: Dict[Tuple[str, str], Tuple[str, str]] = {
    # Heavy Steel & Metallurgical row
    ("HEAVY_STEEL_METALLURGICAL", "HEAVY_STEEL_METALLURGICAL"): (
        "ALLOWED", "Weight distribution check enforced"
    ),
    ("HEAVY_STEEL_METALLURGICAL", "FRAGILE_CERAMICS_GLASS"): (
        "STRICTLY BLOCKED", "Crush & puncture hazard"
    ),
    ("HEAVY_STEEL_METALLURGICAL", "HAZARDOUS_CHEMICALS_OILS"): (
        "ALLOWED", "Subject to proper hazmat containment"
    ),
    ("HEAVY_STEEL_METALLURGICAL", "PACKAGED_FMCG_FOOD_GRAINS"): (
        "CONDITIONAL", "Requires structural steel bulkheads"
    ),
    ("HEAVY_STEEL_METALLURGICAL", "HIGH_VALUE_ELECTRONICS"): (
        "STRICTLY BLOCKED", "Physical vibration & impact risk"
    ),
    # Fragile Ceramics & Glass row
    ("FRAGILE_CERAMICS_GLASS", "HEAVY_STEEL_METALLURGICAL"): (
        "STRICTLY BLOCKED", "Severe crushing hazard"
    ),
    ("FRAGILE_CERAMICS_GLASS", "FRAGILE_CERAMICS_GLASS"): (
        "ALLOWED", "Standard dunnage padding mandatory"
    ),
    ("FRAGILE_CERAMICS_GLASS", "HAZARDOUS_CHEMICALS_OILS"): (
        "STRICTLY BLOCKED", "Chemical corrosion/spill risk"
    ),
    ("FRAGILE_CERAMICS_GLASS", "PACKAGED_FMCG_FOOD_GRAINS"): (
        "CONDITIONAL", "Requires buffer space/soft cargo separation"
    ),
    ("FRAGILE_CERAMICS_GLASS", "HIGH_VALUE_ELECTRONICS"): (
        "CONDITIONAL", "Requires secured cargo strapping"
    ),
    # Hazardous Chemicals & Oils row
    ("HAZARDOUS_CHEMICALS_OILS", "HEAVY_STEEL_METALLURGICAL"): (
        "ALLOWED", "Requires dynamic axle-weight balancing"
    ),
    ("HAZARDOUS_CHEMICALS_OILS", "FRAGILE_CERAMICS_GLASS"): (
        "STRICTLY BLOCKED", "Risk of reactive contamination"
    ),
    ("HAZARDOUS_CHEMICALS_OILS", "HAZARDOUS_CHEMICALS_OILS"): (
        "CONDITIONAL", "Hazchem classification compatibility"
    ),
    ("HAZARDOUS_CHEMICALS_OILS", "PACKAGED_FMCG_FOOD_GRAINS"): (
        "STRICTLY BLOCKED", "Contamination & toxic hazard"
    ),
    ("HAZARDOUS_CHEMICALS_OILS", "HIGH_VALUE_ELECTRONICS"): (
        "STRICTLY BLOCKED", "Corrosive fume/liquid hazard"
    ),
    # Packaged FMCG & Food Grains row
    ("PACKAGED_FMCG_FOOD_GRAINS", "HEAVY_STEEL_METALLURGICAL"): (
        "CONDITIONAL", "Requires physical separation barrier"
    ),
    ("PACKAGED_FMCG_FOOD_GRAINS", "FRAGILE_CERAMICS_GLASS"): (
        "CONDITIONAL", "Fragile cargo isolated"
    ),
    ("PACKAGED_FMCG_FOOD_GRAINS", "HAZARDOUS_CHEMICALS_OILS"): (
        "STRICTLY BLOCKED", "Cross-contamination / odor toxicity"
    ),
    ("PACKAGED_FMCG_FOOD_GRAINS", "PACKAGED_FMCG_FOOD_GRAINS"): (
        "ALLOWED", "Standard moisture/stacking checks"
    ),
    ("PACKAGED_FMCG_FOOD_GRAINS", "HIGH_VALUE_ELECTRONICS"): (
        "ALLOWED", "Moisture-barrier sealing required"
    ),
    # High-Value Electronics row
    ("HIGH_VALUE_ELECTRONICS", "HEAVY_STEEL_METALLURGICAL"): (
        "STRICTLY BLOCKED", "Crushing & tie-down damage risk"
    ),
    ("HIGH_VALUE_ELECTRONICS", "FRAGILE_CERAMICS_GLASS"): (
        "CONDITIONAL", "Requires dual-layer pallet protection"
    ),
    ("HIGH_VALUE_ELECTRONICS", "HAZARDOUS_CHEMICALS_OILS"): (
        "STRICTLY BLOCKED", "Corrosive fume/liquid hazard"
    ),
    ("HIGH_VALUE_ELECTRONICS", "PACKAGED_FMCG_FOOD_GRAINS"): (
        "ALLOWED", "High-security seal & lock check"
    ),
    ("HIGH_VALUE_ELECTRONICS", "HIGH_VALUE_ELECTRONICS"): (
        "ALLOWED", "High-security seal & lock check"
    ),
}


def categorize_goods(goods: str | None) -> str | None:
    """Map a free-text goods description to a canonical commodity category."""
    if not goods:
        return None
    g = goods.strip().lower()
    for keyword, category in COMMODITY_CATEGORIES.items():
        if keyword in g:
            return category
    return None


def check_compatibility(
    shipment_goods: str | None, candidate_goods: str | None
) -> Dict[str, Any]:
    """Check whether two commodity types can be co-loaded.

    Returns a dict with status, note, and whether the pair is blocked.
    Unknown categories are treated as neutral (no blocking).
    """
    primary = categorize_goods(shipment_goods)
    secondary = categorize_goods(candidate_goods)

    if not primary or not secondary:
        return {
            "status": "NEUTRAL",
            "note": "Commodity category not recognized — no compatibility filtering applied",
            "blocked": False,
            "primary": primary,
            "secondary": secondary,
        }

    key = (primary, secondary)
    # Check both directions
    status, note = COMPATIBILITY_MATRIX.get(
        key, COMPATIBILITY_MATRIX.get((secondary, primary), ("ALLOWED", "No specific restriction"))
    )

    return {
        "status": status,
        "note": note,
        "blocked": status == "STRICTLY BLOCKED",
        "primary": primary,
        "secondary": secondary,
    }


def filter_candidates(
    candidates: List[Dict[str, Any]], shipment_goods: str | None
) -> Dict[str, Any]:
    """Filter a list of candidates by commodity compatibility.

    Removes STRICTLY BLOCKED candidates, marks CONDITIONAL ones with notes,
    preserves ALLOWED and NEUTRAL ones.
    """
    filtered: List[Dict[str, Any]] = []
    blocked: List[Dict[str, Any]] = []
    notes: List[str] = []

    for c in candidates:
        extra = c.get("extra", {}) or {}
        candidate_goods = extra.get("goods") or c.get("goods")
        result = check_compatibility(shipment_goods, candidate_goods)

        if result["blocked"]:
            blocked.append({
                "id": c.get("id"),
                "reason": result["note"],
                "primary": result["primary"],
                "secondary": result["secondary"],
            })
            continue

        c2 = dict(c)
        c2["compatibility"] = result
        if result["status"] == "CONDITIONAL":
            notes.append(f"{c.get('id')}: {result['note']}")
        filtered.append(c2)

    return {
        "candidates": filtered,
        "blocked": blocked,
        "compatibility_notes": notes,
        "total_before": len(candidates),
        "total_after": len(filtered),
        "total_blocked": len(blocked),
    }
