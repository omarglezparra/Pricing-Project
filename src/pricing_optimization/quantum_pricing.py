"""Airline pricing optimization business case.

The model turns a small set of airline pricing decisions into a QUBO that can
be solved by exhaustive classical search and represented as an Ising Hamiltonian
for Qiskit/QAOA experiments.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Iterable


@dataclass(frozen=True)
class FareDecision:
    """Binary fare decision for one route/cabin/customer segment."""

    name: str
    baseline_revenue_m: float
    uplift_if_selected_m: float
    risk_cost_m: float
    category: str
    group_id: str | None = None
    current_price: float | None = None
    candidate_price: float | None = None
    expected_demand: float | None = None

    @property
    def net_value_m(self) -> float:
        return self.uplift_if_selected_m - self.risk_cost_m


@dataclass(frozen=True)
class PricingResult:
    selected: tuple[str, ...]
    objective_m: float
    gross_revenue_m: float
    risk_cost_m: float
    penalty_m: float
    bitstring: str


class PricingOptimizationCase:
    """Build and solve a Delta-inspired airline pricing QUBO."""

    def __init__(
        self,
        decisions: Iterable[FareDecision] | None = None,
        max_selected: int = 3,
        conflict_penalty_m: float = 4.0,
        budget_penalty_m: float = 25.0,
        one_hot_groups: Iterable[Iterable[str]] | None = None,
        group_penalty_m: float = 20.0,
    ) -> None:
        self.decisions = tuple(decisions or default_delta_inspired_decisions())
        self.max_selected = max_selected
        self.conflict_penalty_m = conflict_penalty_m
        self.budget_penalty_m = budget_penalty_m
        self.group_penalty_m = group_penalty_m
        self.conflicts = {
            frozenset(("Domestic main cabin discount pullback", "Leisure flash-sale reduction")),
            frozenset(("Transatlantic premium upsell", "Corporate contract fare tightening")),
        }
        self.one_hot_groups = tuple(tuple(group) for group in one_hot_groups or ())

    def score_bits(self, bits: Iterable[int]) -> PricingResult:
        bit_tuple = tuple(int(bit) for bit in bits)
        if len(bit_tuple) != len(self.decisions):
            raise ValueError("Bit vector length must match number of pricing decisions.")

        selected_decisions = [
            decision for bit, decision in zip(bit_tuple, self.decisions) if bit
        ]
        gross = sum(decision.uplift_if_selected_m for decision in selected_decisions)
        risk = sum(decision.risk_cost_m for decision in selected_decisions)
        penalty = self._constraint_penalty_m(selected_decisions)
        objective = gross - risk - penalty
        return PricingResult(
            selected=tuple(decision.name for decision in selected_decisions),
            objective_m=round(objective, 3),
            gross_revenue_m=round(gross, 3),
            risk_cost_m=round(risk, 3),
            penalty_m=round(penalty, 3),
            bitstring="".join(str(bit) for bit in bit_tuple),
        )

    def solve_classically(self) -> PricingResult:
        """Exhaustively solve the small business-case instance."""

        candidates = (
            self.score_bits(bits) for bits in product((0, 1), repeat=len(self.decisions))
        )
        return max(candidates, key=lambda result: result.objective_m)

    def qubo_matrix(self) -> tuple[list[list[float]], float]:
        """Return QUBO matrix Q and constant offset for minimization."""

        n = len(self.decisions)
        q = [[0.0 for _ in range(n)] for _ in range(n)]
        offset = 0.0

        for idx, decision in enumerate(self.decisions):
            q[idx][idx] -= decision.net_value_m

        for pair in self.conflicts:
            if self._has_all_names(pair):
                i, j = self._indices_for_pair(pair)
                q[i][j] += self.conflict_penalty_m

        budget = self.budget_penalty_m
        offset += budget * self.max_selected**2
        for i in range(n):
            q[i][i] += budget * (1 - 2 * self.max_selected)
            for j in range(i + 1, n):
                q[i][j] += 2 * budget

        for group in self.one_hot_groups:
            group_indices = [self._index_for_name(name) for name in group]
            offset += self.group_penalty_m
            for i in group_indices:
                q[i][i] -= self.group_penalty_m
            for idx, i in enumerate(group_indices):
                for j in group_indices[idx + 1 :]:
                    q[i][j] += 2 * self.group_penalty_m

        return q, offset

    def ising_hamiltonian(self):
        """Build a Qiskit SparsePauliOp for the QUBO."""

        from qiskit.quantum_info import SparsePauliOp

        q, offset = self.qubo_matrix()
        n = len(self.decisions)
        coeffs: dict[str, float] = {"I" * n: float(offset)}

        def add_pauli(label: str, value: float) -> None:
            coeffs[label] = coeffs.get(label, 0.0) + float(value)

        for i in range(n):
            add_pauli("I" * n, q[i][i] / 2)
            add_pauli(_z_label(n, i), -q[i][i] / 2)
            for j in range(i + 1, n):
                value = q[i][j]
                add_pauli("I" * n, value / 4)
                add_pauli(_z_label(n, i), -value / 4)
                add_pauli(_z_label(n, j), -value / 4)
                add_pauli(_zz_label(n, i, j), value / 4)

        labels = []
        values = []
        for label, value in coeffs.items():
            if abs(value) > 1e-9:
                labels.append(label)
                values.append(value)
        return SparsePauliOp(labels, coeffs=values)

    def _constraint_penalty_m(self, selected_decisions: list[FareDecision]) -> float:
        selected_names = {decision.name for decision in selected_decisions}
        penalty = 0.0
        if len(selected_decisions) > self.max_selected:
            penalty += self.budget_penalty_m * (len(selected_decisions) - self.max_selected) ** 2
        for pair in self.conflicts:
            if pair.issubset(selected_names):
                penalty += self.conflict_penalty_m
        for group in self.one_hot_groups:
            selected_in_group = len(set(group).intersection(selected_names))
            penalty += self.group_penalty_m * (selected_in_group - 1) ** 2
        return penalty

    def _indices_for_pair(self, pair: frozenset[str]) -> tuple[int, int]:
        names = [decision.name for decision in self.decisions]
        i, j = (names.index(name) for name in pair)
        return min(i, j), max(i, j)

    def _index_for_name(self, name: str) -> int:
        names = [decision.name for decision in self.decisions]
        return names.index(name)

    def _has_all_names(self, names_to_check: frozenset[str]) -> bool:
        names = {decision.name for decision in self.decisions}
        return names_to_check.issubset(names)


def default_delta_inspired_decisions() -> tuple[FareDecision, ...]:
    """Small public-data-calibrated airline pricing scenario."""

    return (
        FareDecision("Domestic main cabin discount pullback", 620.0, 18.0, 8.0, "main_cabin"),
        FareDecision("Premium cabin dynamic upsell", 780.0, 31.0, 7.5, "premium"),
        FareDecision("Corporate contract fare tightening", 540.0, 22.0, 9.0, "corporate"),
        FareDecision("Transatlantic premium upsell", 690.0, 28.0, 6.5, "international"),
        FareDecision("Leisure flash-sale reduction", 450.0, 14.0, 4.0, "leisure"),
        FareDecision("Cargo belly-space price step-up", 180.0, 9.0, 2.0, "cargo"),
    )


def _z_label(num_qubits: int, index: int) -> str:
    chars = ["I"] * num_qubits
    chars[num_qubits - index - 1] = "Z"
    return "".join(chars)


def _zz_label(num_qubits: int, first: int, second: int) -> str:
    chars = ["I"] * num_qubits
    chars[num_qubits - first - 1] = "Z"
    chars[num_qubits - second - 1] = "Z"
    return "".join(chars)


def main() -> None:
    case = PricingOptimizationCase()
    result = case.solve_classically()
    print("Best classical pricing portfolio")
    print(f"Bitstring: {result.bitstring}")
    print(f"Objective uplift: ${result.objective_m:.1f}M")
    print(f"Gross revenue uplift: ${result.gross_revenue_m:.1f}M")
    print(f"Risk cost: ${result.risk_cost_m:.1f}M")
    print(f"Penalty: ${result.penalty_m:.1f}M")
    print("Selected decisions:")
    for name in result.selected:
        print(f"- {name}")


if __name__ == "__main__":
    main()
