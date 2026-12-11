from __future__ import annotations

# Approximate USD rates per 1M tokens: (input_per_1m, output_per_1m).
_MODEL_RATES_PER_1M: tuple[tuple[str, tuple[float, float]], ...] = (
    ("claude-opus", (15.0, 75.0)),
    ("claude-sonnet", (3.0, 15.0)),
    ("claude-haiku", (0.8, 4.0)),
    ("gpt-4o-mini", (0.15, 0.6)),
    ("gpt-4o", (2.5, 10.0)),
    ("o3-mini", (1.1, 4.4)),
    ("o1-mini", (1.1, 4.4)),
    ("gpt-4", (10.0, 30.0)),
)

_DEFAULT_CLOUD_RATE = (1.0, 3.0)


def estimate_llm_cost_usd(
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> float:
    """Estimate call cost in USD from provider/model token counts."""
    safe_in = max(0, input_tokens)
    safe_out = max(0, output_tokens)
    if safe_in == 0 and safe_out == 0:
        return 0.0
    if provider.lower() == "ollama":
        return 0.0

    normalized_model = model.lower()
    in_rate, out_rate = _DEFAULT_CLOUD_RATE
    for prefix, rates in _MODEL_RATES_PER_1M:
        if prefix in normalized_model:
            in_rate, out_rate = rates
            break

    cost = (safe_in * in_rate + safe_out * out_rate) / 1_000_000.0
    return round(cost, 6)
