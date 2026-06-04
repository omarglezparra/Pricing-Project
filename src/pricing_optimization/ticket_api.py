"""API ingestion for ticket-level pricing optimization."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import requests
from requests import HTTPError

from .market_features import MarketFeatures, infer_market_features
from .quantum_pricing import FareDecision, PricingOptimizationCase, PricingResult


@dataclass(frozen=True)
class TicketOffer:
    """Ticket offer returned by a fare or revenue-management API."""

    offer_id: str
    origin: str
    destination: str
    departure_date: str
    cabin: str
    current_price: float
    expected_demand: float
    elasticity: float
    variable_cost: float = 0.0
    market_features: MarketFeatures | None = None
    alternative_prices: tuple[float, ...] = ()

    @property
    def group_id(self) -> str:
        return "|".join(
            [
                self.offer_id,
                self.origin,
                self.destination,
                self.departure_date,
                self.cabin,
            ]
        )


class TicketPricingApiClient:
    """Small REST client for a ticket-pricing API.

    Expected response shape:

    {
      "offers": [
        {
          "offer_id": "ATL-LAX-2026-07-15-MAIN",
          "origin": "ATL",
          "destination": "LAX",
          "departure_date": "2026-07-15",
          "cabin": "main",
          "current_price": 420.0,
          "expected_demand": 180,
          "elasticity": -1.2,
          "variable_cost": 70.0
        }
      ]
    }
    """

    def __init__(
        self,
        base_url: str,
        api_key: str | None = None,
        offers_path: str = "/offers",
        timeout_s: float = 20.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.offers_path = offers_path
        self.timeout_s = timeout_s

    @classmethod
    def from_env(cls) -> "TicketPricingApiClient":
        base_url = os.environ["TICKET_PRICING_API_BASE_URL"]
        return cls(
            base_url=base_url,
            api_key=os.getenv("TICKET_PRICING_API_KEY"),
            offers_path=os.getenv("TICKET_PRICING_API_OFFERS_PATH", "/offers"),
        )

    def fetch_offers(
        self,
        airline: str = "DL",
        origin: str | None = None,
        destination: str | None = None,
        departure_date: str | None = None,
    ) -> tuple[TicketOffer, ...]:
        params = {
            "airline": airline,
            "origin": origin,
            "destination": destination,
            "departure_date": departure_date,
        }
        clean_params = {key: value for key, value in params.items() if value}
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        response = requests.get(
            f"{self.base_url}{self.offers_path}",
            params=clean_params,
            headers=headers,
            timeout=self.timeout_s,
        )
        response.raise_for_status()
        return parse_ticket_offers(response.json())


class SerpApiGoogleFlightsClient:
    """Client for SerpApi Google Flights / Price Insights.

    SerpApi uses https://serpapi.com/search with engine=google_flights. Price
    insight fields are included in the same JSON response when Google returns
    them.
    """

    endpoint = "https://serpapi.com/search"

    def __init__(
        self,
        api_key: str,
        timeout_s: float = 30.0,
        include_airlines: str = "DL",
        currency: str = "USD",
        gl: str = "us",
        hl: str = "en",
    ) -> None:
        self.api_key = api_key
        self.timeout_s = timeout_s
        self.include_airlines = include_airlines
        self.currency = currency
        self.gl = gl
        self.hl = hl

    @classmethod
    def from_env(cls) -> "SerpApiGoogleFlightsClient":
        return cls(
            api_key=os.environ["SERPAPI_API_KEY"],
            include_airlines=os.getenv("SERPAPI_INCLUDE_AIRLINES", "DL"),
            currency=os.getenv("SERPAPI_CURRENCY", "USD"),
            gl=os.getenv("SERPAPI_GL", "us"),
            hl=os.getenv("SERPAPI_HL", "en"),
        )

    def fetch_offers(
        self,
        airline: str = "DL",
        origin: str | None = None,
        destination: str | None = None,
        departure_date: str | None = None,
        return_date: str | None = None,
        travel_class: int = 1,
        trip_type: int = 2,
        adults: int = 1,
        deep_search: bool = False,
        max_offers: int = 5,
    ) -> tuple[TicketOffer, ...]:
        if not origin or not destination or not departure_date:
            raise ValueError("origin, destination, and departure_date are required.")

        params: dict[str, Any] = {
            "engine": "google_flights",
            "api_key": self.api_key,
            "departure_id": origin.upper(),
            "arrival_id": destination.upper(),
            "outbound_date": departure_date,
            "type": trip_type,
            "travel_class": travel_class,
            "adults": adults,
            "currency": self.currency,
            "gl": self.gl,
            "hl": self.hl,
            "include_airlines": airline or self.include_airlines,
        }
        if deep_search:
            params["deep_search"] = "true"
        if return_date:
            params["return_date"] = return_date

        response = requests.get(self.endpoint, params=params, timeout=self.timeout_s)
        _raise_for_status_without_secret(response)
        return parse_serpapi_google_flights(
            response.json(),
            origin=origin.upper(),
            destination=destination.upper(),
            departure_date=departure_date,
            travel_class=travel_class,
            max_offers=max_offers,
        )


def parse_ticket_offers(payload: dict[str, Any]) -> tuple[TicketOffer, ...]:
    raw_offers = payload.get("offers")
    if not isinstance(raw_offers, list):
        raise ValueError("Ticket API response must contain an 'offers' list.")

    return tuple(_parse_offer(item) for item in raw_offers)


def load_ticket_offers(path: str | Path) -> tuple[TicketOffer, ...]:
    with Path(path).open(encoding="utf-8") as file:
        return parse_ticket_offers(json.load(file))


def load_serpapi_offers(path: str | Path) -> tuple[TicketOffer, ...]:
    with Path(path).open(encoding="utf-8") as file:
        payload = json.load(file)
    params = payload.get("search_parameters", {})
    return parse_serpapi_google_flights(
        payload,
        origin=str(params.get("departure_id", "UNK")),
        destination=str(params.get("arrival_id", "UNK")),
        departure_date=str(params.get("outbound_date", "unknown-date")),
        travel_class=int(params.get("travel_class", 1)),
    )


def parse_serpapi_google_flights(
    payload: dict[str, Any],
    origin: str,
    destination: str,
    departure_date: str,
    travel_class: int = 1,
    max_offers: int = 5,
) -> tuple[TicketOffer, ...]:
    """Convert SerpApi Google Flights JSON into optimizer offers."""

    raw_flights = []
    raw_flights.extend(payload.get("best_flights") or [])
    raw_flights.extend(payload.get("other_flights") or [])
    market_prices = tuple(
        sorted(
            {
                round(float(item["price"]), 2)
                for item in raw_flights
                if item.get("price") is not None
            }
        )
    )

    offers = [
        _parse_serpapi_flight(
            item,
            index=index,
            origin=origin,
            destination=destination,
            departure_date=departure_date,
            cabin=_travel_class_name(travel_class),
            price_insights=payload.get("price_insights") or {},
            market_prices=market_prices,
        )
        for index, item in enumerate(raw_flights)
        if item.get("price") is not None
    ]
    offers = offers[:max_offers]
    if not offers and payload.get("price_insights", {}).get("lowest_price") is not None:
        offers.append(
            _offer_from_price_insights(
                payload["price_insights"],
                origin=origin,
                destination=destination,
                departure_date=departure_date,
                cabin=_travel_class_name(travel_class),
            )
        )
    if not offers:
        raise ValueError("SerpApi response did not contain flight prices or price insights.")
    return tuple(offers)


def build_price_optimization_case(
    offers: tuple[TicketOffer, ...],
    price_multipliers: tuple[float, ...] = (0.95, 1.0, 1.05, 1.1),
    group_penalty_m: float = 50.0,
    use_market_features: bool = True,
    analysis_date: date | None = date(2026, 6, 3),
) -> PricingOptimizationCase:
    """Convert ticket offers into a one-price-per-ticket QUBO."""

    decisions: list[FareDecision] = []
    one_hot_groups: list[list[str]] = []

    for raw_offer in offers:
        offer = (
            apply_market_features(raw_offer, analysis_date=analysis_date)
            if use_market_features
            else raw_offer
        )
        group_names = []
        base_revenue = _revenue(offer, offer.current_price)
        for candidate_price in _candidate_prices_for_offer(offer, price_multipliers):
            candidate_revenue = _revenue(offer, candidate_price)
            risk_cost = _risk_cost(offer, candidate_price)
            name = (
                f"{offer.offer_id} {offer.origin}-{offer.destination} {offer.departure_date} "
                f"{offer.cabin} ${candidate_price:.2f}"
            )
            decisions.append(
                FareDecision(
                    name=name,
                    baseline_revenue_m=base_revenue / 1_000_000,
                    uplift_if_selected_m=(candidate_revenue - base_revenue) / 1_000_000,
                    risk_cost_m=risk_cost / 1_000_000,
                    category=offer.cabin,
                    group_id=offer.group_id,
                    current_price=offer.current_price,
                    candidate_price=candidate_price,
                    expected_demand=_demand_at_price(offer, candidate_price),
                )
            )
            group_names.append(name)
        one_hot_groups.append(group_names)

    return PricingOptimizationCase(
        decisions=decisions,
        max_selected=len(offers),
        one_hot_groups=one_hot_groups,
        group_penalty_m=group_penalty_m,
        budget_penalty_m=group_penalty_m,
    )


def optimize_ticket_prices_from_api(
    client: TicketPricingApiClient,
    airline: str = "DL",
    origin: str | None = None,
    destination: str | None = None,
    departure_date: str | None = None,
) -> PricingResult:
    offers = client.fetch_offers(
        airline=airline,
        origin=origin,
        destination=destination,
        departure_date=departure_date,
    )
    case = build_price_optimization_case(offers)
    return case.solve_classically()


def apply_market_features(
    offer: TicketOffer,
    analysis_date: date | None = date(2026, 6, 3),
) -> TicketOffer:
    features = infer_market_features(
        origin=offer.origin,
        destination=offer.destination,
        departure_date=offer.departure_date,
        cabin=offer.cabin,
        current_price=offer.current_price,
        analysis_date=analysis_date,
    )
    return TicketOffer(
        offer_id=offer.offer_id,
        origin=offer.origin,
        destination=offer.destination,
        departure_date=offer.departure_date,
        cabin=offer.cabin,
        current_price=offer.current_price,
        expected_demand=round(offer.expected_demand * features.total_demand_factor, 3),
        elasticity=round(offer.elasticity * features.elasticity_adjustment, 4),
        variable_cost=offer.variable_cost,
        market_features=features,
        alternative_prices=offer.alternative_prices,
    )


def optimize_delta_prices_from_serpapi(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: str | None = None,
    travel_class: int = 1,
) -> PricingResult:
    client = SerpApiGoogleFlightsClient.from_env()
    offers = client.fetch_offers(
        airline="DL",
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        return_date=return_date,
        travel_class=travel_class,
    )
    case = build_price_optimization_case(offers)
    return case.solve_classically()


def _parse_offer(item: dict[str, Any]) -> TicketOffer:
    return TicketOffer(
        offer_id=str(item["offer_id"]),
        origin=str(item["origin"]).upper(),
        destination=str(item["destination"]).upper(),
        departure_date=str(item["departure_date"]),
        cabin=str(item["cabin"]),
        current_price=float(item["current_price"]),
        expected_demand=float(item["expected_demand"]),
        elasticity=float(item["elasticity"]),
        variable_cost=float(item.get("variable_cost", 0.0)),
    )


def _raise_for_status_without_secret(response: requests.Response) -> None:
    try:
        response.raise_for_status()
    except HTTPError as exc:
        message = f"{response.status_code} error from API endpoint."
        try:
            body = response.json()
        except ValueError:
            body = response.text[:300]
        raise HTTPError(message, response=response) from exc


def _parse_serpapi_flight(
    item: dict[str, Any],
    index: int,
    origin: str,
    destination: str,
    departure_date: str,
    cabin: str,
    price_insights: dict[str, Any],
    market_prices: tuple[float, ...],
) -> TicketOffer:
    price = float(item["price"])
    flights = item.get("flights") or []
    airline_names = [
        str(segment.get("airline"))
        for segment in flights
        if segment.get("airline")
    ]
    airline_label = "+".join(airline_names) or "Delta"
    offer_id = f"SERPAPI-{origin}-{destination}-{departure_date}-{cabin}-{index}"
    return TicketOffer(
        offer_id=offer_id,
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        cabin=f"{cabin}:{airline_label}",
        current_price=price,
        expected_demand=_estimate_demand(price, price_insights),
        elasticity=_estimate_elasticity(price, price_insights),
        variable_cost=_estimate_variable_cost(price, cabin),
        alternative_prices=_market_alternative_prices(price, market_prices, price_insights),
    )


def _offer_from_price_insights(
    price_insights: dict[str, Any],
    origin: str,
    destination: str,
    departure_date: str,
    cabin: str,
) -> TicketOffer:
    price = float(price_insights["lowest_price"])
    return TicketOffer(
        offer_id=f"SERPAPI-INSIGHTS-{origin}-{destination}-{departure_date}-{cabin}",
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        cabin=f"{cabin}:price_insights",
        current_price=price,
        expected_demand=_estimate_demand(price, price_insights),
        elasticity=_estimate_elasticity(price, price_insights),
        variable_cost=_estimate_variable_cost(price, cabin),
        alternative_prices=_market_alternative_prices(price, (price,), price_insights),
    )


def _revenue(offer: TicketOffer, price: float) -> float:
    demand = _demand_at_price(offer, price)
    return max(price - offer.variable_cost, 0.0) * demand


def _candidate_prices_for_offer(
    offer: TicketOffer,
    fallback_multipliers: tuple[float, ...],
) -> tuple[float, ...]:
    if offer.alternative_prices:
        return tuple(sorted({round(price, 2) for price in offer.alternative_prices}))
    return tuple(
        sorted({round(offer.current_price * multiplier, 2) for multiplier in fallback_multipliers})
    )


def _market_alternative_prices(
    current_price: float,
    market_prices: tuple[float, ...],
    price_insights: dict[str, Any],
    max_candidates: int = 4,
) -> tuple[float, ...]:
    prices = {round(current_price, 2)}
    lower = sorted(
        {price for price in market_prices if price < current_price},
        reverse=True,
    )
    higher = sorted({price for price in market_prices if price > current_price})

    for price in lower[:1]:
        prices.add(round(price, 2))
    for price in higher[:2]:
        prices.add(round(price, 2))

    typical = price_insights.get("typical_price_range")
    if isinstance(typical, list) and len(typical) == 2:
        for price in typical:
            if price:
                prices.add(round(float(price), 2))

    ranked = sorted(
        prices,
        key=lambda price: (abs(price - current_price), price),
    )
    return tuple(sorted(ranked[:max_candidates]))


def _demand_at_price(offer: TicketOffer, price: float) -> float:
    price_ratio = price / offer.current_price
    return max(offer.expected_demand * price_ratio**offer.elasticity, 0.0)


def _risk_cost(offer: TicketOffer, price: float) -> float:
    change = abs(price - offer.current_price) / offer.current_price
    return offer.expected_demand * offer.current_price * change**2 * 0.2


def _estimate_demand(price: float, price_insights: dict[str, Any]) -> float:
    price_level = str(price_insights.get("price_level", "")).lower()
    base = 100.0
    if price_level == "low":
        base = 120.0
    elif price_level == "high":
        base = 75.0

    typical = price_insights.get("typical_price_range")
    if isinstance(typical, list) and len(typical) == 2 and typical[0] and typical[1]:
        midpoint = (float(typical[0]) + float(typical[1])) / 2
        if midpoint > 0:
            base *= max(min(midpoint / price, 1.4), 0.6)
    return round(base, 3)


def _estimate_elasticity(price: float, price_insights: dict[str, Any]) -> float:
    typical = price_insights.get("typical_price_range")
    if isinstance(typical, list) and len(typical) == 2 and typical[0] and typical[1]:
        low, high = float(typical[0]), float(typical[1])
        if price > high:
            return -1.35
        if price < low:
            return -0.85
    price_level = str(price_insights.get("price_level", "")).lower()
    if price_level == "high":
        return -1.3
    if price_level == "low":
        return -0.85
    return -1.05


def _estimate_variable_cost(price: float, cabin: str) -> float:
    cabin_lower = cabin.lower()
    if "business" in cabin_lower or "first" in cabin_lower:
        return price * 0.32
    if "premium" in cabin_lower:
        return price * 0.25
    return price * 0.18


def _travel_class_name(travel_class: int) -> str:
    return {
        1: "economy",
        2: "premium_economy",
        3: "business",
        4: "first",
    }.get(travel_class, "economy")


def main() -> None:
    serpapi_key = os.getenv("SERPAPI_API_KEY")
    if serpapi_key:
        client = SerpApiGoogleFlightsClient(api_key=serpapi_key)
        offers = client.fetch_offers(
            airline="DL",
            origin=os.getenv("SERPAPI_DEPARTURE_ID", "ATL"),
            destination=os.getenv("SERPAPI_ARRIVAL_ID", "LAX"),
            departure_date=os.getenv("SERPAPI_OUTBOUND_DATE", "2026-07-15"),
            return_date=os.getenv("SERPAPI_RETURN_DATE"),
            travel_class=int(os.getenv("SERPAPI_TRAVEL_CLASS", "1")),
        )
    else:
        sample_path = Path("data/sample_delta_serpapi_google_flights.json")
        offers = load_serpapi_offers(sample_path)
    enriched_offers = tuple(apply_market_features(offer) for offer in offers)
    case = build_price_optimization_case(enriched_offers, use_market_features=False)
    result = case.solve_classically()
    print("Optimized Delta ticket prices from SerpApi Google Flights")
    print_market_feature_summary(enriched_offers)
    print(f"Objective uplift: ${result.objective_m:.4f}M")
    for name in result.selected:
        print(f"- {name}")


def print_market_feature_summary(offers: tuple[TicketOffer, ...]) -> None:
    if not offers or not offers[0].market_features:
        return
    features = offers[0].market_features
    print("Focused business case variables")
    print(f"Route type: {features.route_type}")
    print(f"Month: {features.month}")
    print(f"Day of week: {features.day_of_week}")
    print(f"Season: {features.season}")
    print(f"Days to departure: {features.days_to_departure}")
    print(f"Booking window: {features.booking_window}")
    print(f"Event: {features.event_name or 'none'}")
    print(f"Competitor average price: ${features.competitor_avg_price:.2f}" if features.competitor_avg_price else "Competitor average price: unavailable")
    print(f"Competitor price index: {features.competitor_price_index}" if features.competitor_price_index else "Competitor price index: unavailable")
    print(f"Total demand factor: {features.total_demand_factor}")
    print(f"Elasticity adjustment: {features.elasticity_adjustment}")


if __name__ == "__main__":
    main()
