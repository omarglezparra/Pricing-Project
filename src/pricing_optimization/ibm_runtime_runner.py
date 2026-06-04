"""Optional IBM Quantum Runtime runner for the pricing QUBO."""

from __future__ import annotations

import os

from qiskit import transpile
from qiskit.circuit.library import QAOAAnsatz
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2 as Sampler

from .quantum_ticket_circuit import build_focused_ticket_case


def run_on_ibm_quantum(
    backend_name: str = "ibm_brisbane",
    reps: int = 1,
    shots: int = 2048,
) -> object:
    """Submit a shallow QAOA pricing circuit to IBM Quantum hardware."""

    token = os.getenv("IBM_QUANTUM_TOKEN")
    if not token:
        raise RuntimeError("Set IBM_QUANTUM_TOKEN before submitting to IBM Quantum.")

    service = QiskitRuntimeService(channel="ibm_quantum", token=token)
    backend = service.backend(backend_name)

    case = build_focused_ticket_case()
    cost_operator = case.ising_hamiltonian()
    circuit = QAOAAnsatz(cost_operator=cost_operator, reps=reps)
    circuit.measure_all()

    parameter_values = [0.35] * circuit.num_parameters
    bound_circuit = circuit.assign_parameters(parameter_values)
    isa_circuit = transpile(bound_circuit, backend=backend, optimization_level=3)

    sampler = Sampler(backend)
    job = sampler.run([isa_circuit], shots=shots)
    return job.result()


if __name__ == "__main__":
    print(run_on_ibm_quantum())
