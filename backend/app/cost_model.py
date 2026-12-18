from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from app.schemas import CostEstimateResponse, ModelMonthlyCost, RoutingMonthlyCost

PRICING_PATH = Path(__file__).resolve().parent / "model_pricing.json"


def load_pricing_config() -> dict:
    return json.loads(PRICING_PATH.read_text(encoding="utf-8"))


def calculate_monthly_estimate(
    *,
    daily_volume: int,
    avg_input_tokens: int,
    avg_output_tokens: int,
    cheap_model_id: Optional[str] = None,
    strong_model_id: Optional[str] = None,
    cheap_share: float = 0.70,
    strong_share: float = 0.30,
) -> CostEstimateResponse:
    cfg = load_pricing_config()
    usd_to_inr = float(cfg.get("usd_to_inr", 85.0))
    days = int(cfg.get("days_per_month", 30))
    monthly_requests = daily_volume * days
    monthly_input_tokens = monthly_requests * avg_input_tokens
    monthly_output_tokens = monthly_requests * avg_output_tokens

    model_costs: list[ModelMonthlyCost] = []
    by_id: dict[str, ModelMonthlyCost] = {}

    for m in cfg["models"]:
        in_price = float(m["input_per_million_usd"])
        out_price = float(m["output_per_million_usd"])
        monthly_usd = (
            (monthly_input_tokens / 1_000_000) * in_price
            + (monthly_output_tokens / 1_000_000) * out_price
        )
        monthly_inr = monthly_usd * usd_to_inr
        entry = ModelMonthlyCost(
            model=m["id"],
            provider=m["provider"],
            label=m["label"],
            tier=m["tier"],
            input_per_million_usd=in_price,
            output_per_million_usd=out_price,
            monthly_cost_usd=round(monthly_usd, 2),
            monthly_cost_inr=round(monthly_inr, 2),
        )
        model_costs.append(entry)
        by_id[m["id"]] = entry

    cheap_id = cheap_model_id or cfg.get("default_cheap_model", "gemini-2.5-flash")
    strong_id = strong_model_id or cfg.get("default_strong_model", "claude-3-5-sonnet-latest")
    if cheap_id not in by_id:
        raise ValueError(f"Unknown cheap_model: {cheap_id}")
    if strong_id not in by_id:
        raise ValueError(f"Unknown strong_model: {strong_id}")

    cheap_entry = by_id[cheap_id]
    strong_entry = by_id[strong_id]

    routed_usd = cheap_share * cheap_entry.monthly_cost_usd + strong_share * strong_entry.monthly_cost_usd
    routed_inr = routed_usd * usd_to_inr
    savings_inr = max(0.0, strong_entry.monthly_cost_inr - routed_inr)
    savings_pct = (
        round((savings_inr / strong_entry.monthly_cost_inr) * 100, 1)
        if strong_entry.monthly_cost_inr > 0
        else 0.0
    )

    routing = RoutingMonthlyCost(
        cheap_model=cheap_entry.label,
        strong_model=strong_entry.label,
        cheap_share=cheap_share,
        strong_share=strong_share,
        monthly_cost_usd=round(routed_usd, 2),
        monthly_cost_inr=round(routed_inr, 2),
        savings_vs_strong_inr=round(savings_inr, 2),
        savings_vs_strong_pct=savings_pct,
    )

    return CostEstimateResponse(
        daily_volume=daily_volume,
        monthly_requests=monthly_requests,
        avg_input_tokens=avg_input_tokens,
        avg_output_tokens=avg_output_tokens,
        usd_to_inr=usd_to_inr,
        models=model_costs,
        routing=routing,
    )
