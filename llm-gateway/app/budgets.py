"""Per-team monthly budget enforcement (pure, easily testable)."""

from __future__ import annotations

from dataclasses import dataclass

from .config import TeamConfig

WARNING_THRESHOLD = 0.80  # flag teams at >= 80% of either budget


@dataclass
class BudgetDecision:
    allowed: bool
    warning: bool
    reason: str | None
    cost_percent_used: float
    token_percent_used: float


def _percent(used: float, limit: float) -> float:
    if limit <= 0:
        return 100.0
    return round(100.0 * used / limit, 2)


def check_budget(
    team: TeamConfig,
    used_cost_usd: float,
    used_tokens: int,
    estimated_prompt_tokens: int,
    estimated_prompt_cost_usd: float,
) -> BudgetDecision:
    """Decide whether a request may proceed.

    A request is rejected when the team is already at/over budget, or
    when the *estimated prompt alone* would push it over. (Completion
    cost is only known afterwards, so a request can land slightly over
    budget; the next one is then rejected. That mirrors how real
    gateways behave without pre-authorising a maximum.)
    """
    cost_pct = _percent(used_cost_usd, team.monthly_budget_usd)
    token_pct = _percent(used_tokens, team.monthly_token_budget)
    warning = (
        cost_pct >= WARNING_THRESHOLD * 100
        or token_pct >= WARNING_THRESHOLD * 100
    )

    if used_cost_usd >= team.monthly_budget_usd:
        return BudgetDecision(False, True,
                              "monthly cost budget exceeded", cost_pct, token_pct)
    if used_tokens >= team.monthly_token_budget:
        return BudgetDecision(False, True,
                              "monthly token budget exceeded", cost_pct, token_pct)
    if used_cost_usd + estimated_prompt_cost_usd > team.monthly_budget_usd:
        return BudgetDecision(False, True,
                              "estimated prompt cost exceeds remaining budget",
                              cost_pct, token_pct)
    if used_tokens + estimated_prompt_tokens > team.monthly_token_budget:
        return BudgetDecision(False, True,
                              "estimated prompt tokens exceed remaining budget",
                              cost_pct, token_pct)
    return BudgetDecision(True, warning, None, cost_pct, token_pct)
