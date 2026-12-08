"""Rekenregels: kosten, terugverdientijd en prioriteit."""
from datetime import date

from .models import Project

URGENCY_RANK = {"must": 0, "soon": 1, "wish": 2}
STATUS_ORDER = ["idea", "research", "quote", "planned", "in_progress", "done", "dropped"]
CLOSED_STATUSES = {"done", "dropped"}


def chosen_quote(p: Project):
    return next((q for q in p.quotes if q.chosen), None)


def expected_cost(p: Project) -> dict:
    """Beste schatting van wat een project kost.

    Volgorde: gekozen offerte > kostenraming (min/max) > goedkoopste offerte.
    """
    q = chosen_quote(p)
    if q:
        return {"min_cents": q.amount_cents, "max_cents": q.amount_cents, "source": "chosen_quote"}
    lo, hi = p.cost_min_cents, p.cost_max_cents
    if lo is not None or hi is not None:
        lo = lo if lo is not None else hi
        hi = hi if hi is not None else lo
        return {"min_cents": lo, "max_cents": hi, "source": "estimate"}
    if p.quotes:
        amounts = [x.amount_cents for x in p.quotes]
        return {"min_cents": min(amounts), "max_cents": max(amounts), "source": "quotes"}
    return {"min_cents": None, "max_cents": None, "source": "unknown"}


def payback(p: Project) -> dict | None:
    s = p.sustainability
    if s is None:
        return None
    investment = s.investment_cents
    source = "manual"
    if investment is None:
        cost = expected_cost(p)
        if cost["min_cents"] is not None:
            investment = (cost["min_cents"] + cost["max_cents"]) // 2
            source = cost["source"]
        else:
            source = "unknown"
    net = None if investment is None else max(investment - (s.subsidy_cents or 0), 0)
    years = None
    if net is not None and s.annual_savings_cents and s.annual_savings_cents > 0:
        years = round(net / s.annual_savings_cents, 1)
    lifetime_net = None
    if net is not None and s.annual_savings_cents is not None and s.lifetime_years:
        lifetime_net = s.annual_savings_cents * s.lifetime_years - net
    return {
        "investment_cents": investment,
        "investment_source": source,
        "net_investment_cents": net,
        "payback_years": years,
        "lifetime_net_savings_cents": lifetime_net,
        "pays_back_within_lifetime": (
            None if years is None or not s.lifetime_years else years <= s.lifetime_years
        ),
    }


def priority_key(p: Project):
    """Sorteersleutel: open projecten eerst, dan urgentie, waarde (hoog eerst), datum."""
    closed = p.status in CLOSED_STATUSES
    return (
        closed,
        URGENCY_RANK.get(p.urgency, 9),
        -(p.value_score or 0),
        p.target_date or date.max,
        p.id,
    )


def pro_con_balance(p: Project) -> int:
    return sum(pc.weight if pc.kind == "pro" else -pc.weight for pc in p.pros_cons)
