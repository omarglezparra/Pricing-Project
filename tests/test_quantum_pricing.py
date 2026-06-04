from src.pricing_optimization.quantum_pricing import PricingOptimizationCase
from src.pricing_optimization.ticket_api import (
    apply_market_features,
    build_price_optimization_case,
    load_serpapi_offers,
    load_ticket_offers,
)


def test_classical_solution_is_feasible_and_positive():
    case = PricingOptimizationCase()
    result = case.solve_classically()

    assert result.objective_m > 0
    assert len(result.selected) <= case.max_selected
    assert len(result.bitstring) == len(case.decisions)


def test_qubo_matches_scoring_order_for_best_solution():
    case = PricingOptimizationCase()
    result = case.solve_classically()
    q, offset = case.qubo_matrix()
    bits = [int(bit) for bit in result.bitstring]
    energy = offset
    for i, bit_i in enumerate(bits):
        energy += q[i][i] * bit_i
        for j in range(i + 1, len(bits)):
            energy += q[i][j] * bit_i * bits[j]

    assert round(energy, 3) == -result.objective_m


def test_ticket_api_offers_build_one_price_per_ticket_case():
    offers = load_ticket_offers("data/sample_delta_ticket_offers.json")
    case = build_price_optimization_case(offers)
    result = case.solve_classically()

    assert len(result.selected) == len(offers)
    assert result.objective_m > 0
    assert all("$" in selected for selected in result.selected)


def test_serpapi_google_flights_payload_builds_delta_offers():
    offers = load_serpapi_offers("data/sample_delta_serpapi_google_flights.json")
    case = build_price_optimization_case(offers)
    result = case.solve_classically()

    assert len(offers) == 3
    assert len(result.selected) == len(offers)
    assert all("ATL-LAX" in selected for selected in result.selected)
    assert {decision.candidate_price for decision in case.decisions[:4]} == {
        380.0,
        420.0,
        455.0,
        510.0,
    }


def test_market_features_are_applied_to_focused_delta_example():
    offer = load_serpapi_offers("data/sample_delta_serpapi_google_flights.json")[0]
    enriched = apply_market_features(offer)

    assert enriched.market_features is not None
    assert enriched.market_features.route_type == "domestic"
    assert enriched.market_features.month == 7
    assert enriched.market_features.season == "summer_peak"
    assert enriched.market_features.event_name == "Los Angeles summer peak travel period"
    assert enriched.expected_demand > offer.expected_demand
