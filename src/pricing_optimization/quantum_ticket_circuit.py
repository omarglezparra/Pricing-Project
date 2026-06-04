"""Build the QAOA circuit for the focused Delta ticket-pricing case."""

from __future__ import annotations

from qiskit.circuit import QuantumCircuit
from qiskit.circuit.library import QAOAAnsatz

from .quantum_pricing import PricingOptimizationCase
from .ticket_api import (
    apply_market_features,
    build_price_optimization_case,
    load_serpapi_offers,
)


def build_focused_ticket_case() -> PricingOptimizationCase:
    """Return the 12-variable ATL-LAX ticket-pricing QUBO case."""

    offers = load_serpapi_offers("data/sample_delta_serpapi_google_flights.json")
    enriched_offers = tuple(apply_market_features(offer) for offer in offers)
    return build_price_optimization_case(enriched_offers, use_market_features=False)


def build_qaoa_circuit(
    case: PricingOptimizationCase | None = None,
    reps: int = 1,
    gamma: float = 0.35,
    beta: float = 0.7,
    measure: bool = True,
) -> QuantumCircuit:
    """Build a bound QAOA circuit for the pricing Hamiltonian."""

    pricing_case = case or build_focused_ticket_case()
    cost_operator = pricing_case.ising_hamiltonian()
    ansatz = QAOAAnsatz(cost_operator=cost_operator, reps=reps)
    values = _qaoa_parameter_values(ansatz.num_parameters, gamma=gamma, beta=beta)
    circuit = ansatz.assign_parameters(values)
    if measure:
        circuit.measure_all()
    return circuit.decompose(reps=1)


def _qaoa_parameter_values(
    num_parameters: int,
    gamma: float,
    beta: float,
) -> list[float]:
    values = []
    for idx in range(num_parameters):
        values.append(gamma if idx % 2 == 0 else beta)
    return values


def main() -> None:
    case = build_focused_ticket_case()
    circuit = build_qaoa_circuit(case)
    print("Focused Delta ticket-pricing QAOA circuit")
    print(f"Logical qubits: {circuit.num_qubits}")
    print(f"Classical bits: {circuit.num_clbits}")
    print(f"Pricing decisions: {len(case.decisions)}")
    print(f"QAOA parameters after binding: {circuit.num_parameters}")
    print(f"Circuit depth: {circuit.depth()}")
    print(f"Operations: {circuit.count_ops()}")
    print("Compact circuit recipe:")
    print("1. H on q[0] ... q[11] to create superposition over all price choices.")
    print("2. exp(-i * gamma * H_pricing) applies the QUBO pricing objective.")
    print("3. exp(-i * beta * H_mixer) mixes probability between candidate solutions.")
    print("4. Measure q[0] ... q[11] into 12 classical bits.")


if __name__ == "__main__":
    main()
