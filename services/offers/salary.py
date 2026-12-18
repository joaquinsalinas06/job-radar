"""Salaries as stated, plus one comparable number: soles per month. Rates live in config/salary.yaml."""
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

import yaml

_CONFIG = Path(__file__).parent.parent.parent / "config" / "salary.yaml"
PERIODS = ("month", "year", "hour")


@lru_cache(maxsize=1)
def salary_config() -> dict:
    return yaml.safe_load(_CONFIG.read_text(encoding="utf-8"))


def monthly_pen(low: Optional[float], high: Optional[float], currency: Optional[str], period: Optional[str]) -> Optional[float]:
    """Midpoint in soles per month, or None when it cannot be trusted or compared."""
    cfg = salary_config()
    values = [v for v in (low, high) if v and v > 0]
    rate = cfg["rates_to_pen"].get((currency or "").upper())
    if not values or not rate or period not in PERIODS:
        return None
    factor = {"month": 1.0, "year": 1 / 12, "hour": float(cfg["hours_per_month"])}[period]
    monthly = sum(values) / len(values) * rate * factor
    floor, ceiling = cfg["plausible_monthly_pen"]
    return round(monthly, 2) if floor <= monthly <= ceiling else None


def apply_salary(job, low: Optional[float], high: Optional[float], currency: Optional[str], period: Optional[str]) -> bool:
    """Store a stated salary on the job. Implausible or incomplete data is ignored."""
    monthly = monthly_pen(low, high, currency, period)
    if monthly is None:
        return False
    job.salary_min, job.salary_max = low or high, high if high and high != low else None
    job.salary_currency, job.salary_period, job.salary_monthly = currency.upper(), period, monthly
    if period == "hour":
        # Hourly work rarely says it is full time (often a few hours a month): don't invent a monthly figure.
        job.salary_monthly = None
    return True


_CARD = re.compile(r"(S/\.?|US\$)\s*([\d.]+(?:,\d{1,2})?)\s*\((Mensual|Anual|Por hora)\)", re.I)


def computrabajo_salary(card_text: str) -> Optional[tuple[float, str, str]]:
    """Computrabajo writes it one way on every card: "S/. 4.000,00 (Mensual)"."""
    match = _CARD.search(card_text)
    if not match:
        return None
    symbol, amount, period = match.groups()
    value = float(amount.replace(".", "").replace(",", "."))
    return value, "USD" if symbol.upper().startswith("US") else "PEN", {"mensual": "month", "anual": "year"}.get(period.lower(), "hour")
