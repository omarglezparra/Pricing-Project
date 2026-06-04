"""Market feature engineering for airline ticket pricing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime


US_AIRPORTS = {
    "ATL",
    "BOS",
    "DTW",
    "JFK",
    "LAX",
    "LGA",
    "MSP",
    "SEA",
    "SFO",
    "SLC",
}


@dataclass(frozen=True)
class MarketEvent:
    destination: str
    start_date: str
    end_date: str
    name: str
    demand_factor: float
    elasticity_factor: float


@dataclass(frozen=True)
class MarketFeatures:
    month: int
    day_of_week: str
    season: str
    days_to_departure: int
    booking_window: str
    route_type: str
    event_name: str | None
    season_factor: float
    day_of_week_factor: float
    booking_window_factor: float
    event_factor: float
    cabin_factor: float
    competitor_avg_price: float | None
    competitor_price_index: float | None
    competitor_factor: float
    total_demand_factor: float
    elasticity_adjustment: float


DEFAULT_EVENTS = (
    MarketEvent(
        destination="LAX",
        start_date="2026-07-01",
        end_date="2026-08-15",
        name="Los Angeles summer peak travel period",
        demand_factor=1.12,
        elasticity_factor=0.92,
    ),
)

DEFAULT_COMPETITOR_AVG_PRICES = {
    ("ATL", "LAX", "2026-07-15", "economy"): 389.0,
}


def infer_market_features(
    origin: str,
    destination: str,
    departure_date: str,
    cabin: str,
    current_price: float,
    analysis_date: date | None = None,
    competitor_avg_prices: dict[tuple[str, str, str, str], float] | None = None,
    events: tuple[MarketEvent, ...] = DEFAULT_EVENTS,
) -> MarketFeatures:
    departure = date.fromisoformat(departure_date)
    analysis = analysis_date or date.today()
    days_to_departure = max((departure - analysis).days, 0)
    season = _season_for_month(departure.month)
    day_name = departure.strftime("%A")
    route_type = _route_type(origin, destination)
    event = _matching_event(destination, departure, events)
    competitor_price = _competitor_price(
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        cabin=cabin,
        competitor_avg_prices=competitor_avg_prices or DEFAULT_COMPETITOR_AVG_PRICES,
    )
    competitor_index = (
        round(current_price / competitor_price, 4)
        if competitor_price and competitor_price > 0
        else None
    )
    competitor_factor = _competitor_demand_factor(competitor_index)
    season_factor = _season_factor(season)
    day_factor = _day_of_week_factor(day_name, route_type)
    booking_window = _booking_window(days_to_departure)
    booking_factor = _booking_window_factor(booking_window)
    event_factor = event.demand_factor if event else 1.0
    cabin_factor = _cabin_factor(cabin)
    elasticity_adjustment = (
        _booking_window_elasticity_factor(booking_window)
        * (event.elasticity_factor if event else 1.0)
        * _cabin_elasticity_factor(cabin)
    )
    total_factor = (
        season_factor
        * day_factor
        * booking_factor
        * event_factor
        * cabin_factor
        * competitor_factor
    )
    return MarketFeatures(
        month=departure.month,
        day_of_week=day_name,
        season=season,
        days_to_departure=days_to_departure,
        booking_window=booking_window,
        route_type=route_type,
        event_name=event.name if event else None,
        season_factor=round(season_factor, 4),
        day_of_week_factor=round(day_factor, 4),
        booking_window_factor=round(booking_factor, 4),
        event_factor=round(event_factor, 4),
        cabin_factor=round(cabin_factor, 4),
        competitor_avg_price=competitor_price,
        competitor_price_index=competitor_index,
        competitor_factor=round(competitor_factor, 4),
        total_demand_factor=round(total_factor, 4),
        elasticity_adjustment=round(elasticity_adjustment, 4),
    )


def _season_for_month(month: int) -> str:
    if month in (6, 7, 8):
        return "summer_peak"
    if month in (11, 12):
        return "holiday_peak"
    if month in (3, 4):
        return "spring_break"
    if month in (1, 2):
        return "winter_soft"
    return "shoulder"


def _season_factor(season: str) -> float:
    return {
        "summer_peak": 1.18,
        "holiday_peak": 1.25,
        "spring_break": 1.12,
        "winter_soft": 0.88,
        "shoulder": 1.0,
    }[season]


def _day_of_week_factor(day_name: str, route_type: str) -> float:
    if route_type == "domestic" and day_name in {"Monday", "Thursday", "Friday", "Sunday"}:
        return 1.08
    if route_type == "international" and day_name in {"Friday", "Saturday", "Sunday"}:
        return 1.1
    if day_name in {"Tuesday", "Wednesday"}:
        return 0.96
    return 1.0


def _booking_window(days_to_departure: int) -> str:
    if days_to_departure <= 7:
        return "last_minute"
    if days_to_departure <= 21:
        return "near_departure"
    if days_to_departure <= 60:
        return "mid_window"
    return "early_booking"


def _booking_window_factor(window: str) -> float:
    return {
        "last_minute": 0.78,
        "near_departure": 0.92,
        "mid_window": 1.05,
        "early_booking": 1.12,
    }[window]


def _booking_window_elasticity_factor(window: str) -> float:
    return {
        "last_minute": 0.7,
        "near_departure": 0.85,
        "mid_window": 1.0,
        "early_booking": 1.12,
    }[window]


def _route_type(origin: str, destination: str) -> str:
    if origin.upper() in US_AIRPORTS and destination.upper() in US_AIRPORTS:
        return "domestic"
    return "international"


def _matching_event(
    destination: str,
    departure: date,
    events: tuple[MarketEvent, ...],
) -> MarketEvent | None:
    for event in events:
        if event.destination.upper() != destination.upper():
            continue
        start = date.fromisoformat(event.start_date)
        end = date.fromisoformat(event.end_date)
        if start <= departure <= end:
            return event
    return None


def _competitor_price(
    origin: str,
    destination: str,
    departure_date: str,
    cabin: str,
    competitor_avg_prices: dict[tuple[str, str, str, str], float],
) -> float | None:
    cabin_key = cabin.split(":")[0].lower()
    return competitor_avg_prices.get(
        (origin.upper(), destination.upper(), departure_date, cabin_key)
    )


def _competitor_demand_factor(index: float | None) -> float:
    if index is None:
        return 1.0
    if index <= 0.9:
        return 1.1
    if index >= 1.12:
        return 0.88
    return 1.0


def _cabin_factor(cabin: str) -> float:
    cabin_lower = cabin.lower()
    if "business" in cabin_lower or "first" in cabin_lower:
        return 0.74
    if "premium" in cabin_lower:
        return 0.86
    return 1.0


def _cabin_elasticity_factor(cabin: str) -> float:
    cabin_lower = cabin.lower()
    if "business" in cabin_lower or "first" in cabin_lower:
        return 0.72
    if "premium" in cabin_lower:
        return 0.82
    return 1.0
