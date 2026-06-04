# Quantum Pricing Optimization Business Case: Airline Revenue Management

## Executive Case

Airline pricing is a high-dimensional optimization problem: each route, cabin, customer segment, booking window, loyalty offer, and competitive response creates another decision variable. Classical revenue management systems are excellent for many cases, but mixed pricing, inventory, and bundling problems can become combinatorial very quickly.

This business case uses Delta Air Lines as the public financial reference point and Qiskit/IBM Quantum as the implementation stack. It does not claim current quantum hardware has already demonstrated broad commercial superiority over classical airline pricing systems. The defensible claim is narrower: quantum methods may become valuable for specific pricing portfolios where combinatorial interactions dominate and where hybrid quantum-classical workflows can find strong candidate solutions faster or with better search diversity than selected classical heuristics.

## Public Delta Financial Anchors

Source: Delta Air Lines, "Delta Air Lines Announces December Quarter and Full Year 2024 Financial Results," January 10, 2025: https://ir.delta.com/news/news-details/2025/Delta-Air-Lines-Announces-December-Quarter-and-Full-Year-2024-Financial-Results/default.aspx

| Public metric | Value |
| --- | ---: |
| FY2024 GAAP operating revenue | $61.6B |
| FY2024 adjusted operating revenue | $57.0B |
| FY2024 adjusted pre-tax income | $5.2B |
| FY2024 adjusted operating margin | 10.6% |
| FY2024 free cash flow | $3.4B |
| Premium and loyalty contribution | 57% of total revenue |
| Q4 2024 total revenue growth | 5.7% year over year |
| Q1 2025 revenue guide | Up 7% to 9% year over year |

The model in this repository uses these values as scale context only. It does not use Delta internal route, fare, booking, inventory, or customer data.

## Pricing Problem

The pilot problem is a portfolio selection task: choose which pricing actions to activate across route/cabin/customer segments while accounting for uplift, demand risk, customer/brand risk, and conflicts between actions.

| Decision | Business interpretation |
| --- | --- |
| Domestic main cabin discount pullback | Reduce low-yield discounting where demand is strong. |
| Premium cabin dynamic upsell | Increase targeted premium upsell offers, aligned with Delta's public premium strength. |
| Corporate contract fare tightening | Adjust corporate fare fences where managed corporate demand is strong. |
| Transatlantic premium upsell | Test premium pricing on international routes where public commentary showed sequential strength. |
| Leisure flash-sale reduction | Reduce promotional depth in selected leisure windows. |
| Cargo belly-space price step-up | Raise cargo pricing on constrained belly capacity, aligned with public cargo growth commentary. |

Each decision is binary in the demonstrator: `1` means activate, `0` means do not activate. The objective maximizes estimated annual contribution uplift after risk costs and constraint penalties.

## Focused Ticket Pricing Example

The live API example focuses on one Delta market:

| Field | Value |
| --- | --- |
| Airline | Delta, filtered through `include_airlines=DL` |
| Route | ATL to LAX |
| Departure date | 2026-07-15 |
| Cabin | Economy |
| API source | SerpApi Google Flights |

The model enriches each public fare with classical business variables before creating the quantum-ready QUBO:

| Variable | How it is used |
| --- | --- |
| Month | July maps to summer peak demand. |
| Day of week | The departure date maps to Wednesday, which is handled differently from Monday/Friday/Sunday peaks. |
| Season | Summer peak increases expected demand. |
| Days to departure | The booking window changes demand and price sensitivity. |
| Booking window | Early, mid-window, near-departure, or last-minute pricing behavior. |
| Domestic vs international | ATL-LAX is domestic; international routes would receive different demand factors. |
| Event factor | LAX has a summer peak travel event factor in the demo. |
| Cabin factor | Economy, premium, business, and first class have different demand levels and elasticities. |
| Competitor average price | Used to compare Delta's public price against the market. |
| Competitor price index | Delta price divided by competitor average price. |
| Demand factor | Multiplies API-derived expected demand. |
| Elasticity adjustment | Changes price sensitivity before candidate prices are scored. |

These variables are not encoded as qubits directly. They are classical preprocessing features that produce better demand and elasticity estimates. The qubits are reserved for the binary price choices.

The price candidates are now anchored to the next best public market alternatives. Instead of blindly testing `-5%`, current, `+5%`, and `+10%`, the SerpApi workflow builds candidate prices from:

- the current Delta public fare,
- nearby observed fares returned by Google Flights for the same market,
- Google Flights price-insight range values when available.

For example, if the current Delta fare is `$420` and the same SerpApi response shows nearby alternatives at `$455` and `$510`, the QUBO tests those actual market alternatives. This makes the pricing recommendation easier to explain commercially because the model is asking whether Delta should hold its current fare or move toward a real next-best market price.

## Why Quantum Can Be Relevant

The pricing task maps naturally to a QUBO, which is a native form for many quantum optimization approaches:

```text
minimize x'Qx + c
where x_i is 0 or 1
```

This matters because airline pricing often contains pairwise and higher-order interactions:

- Raising one fare can shift demand into another cabin or competitor.
- Corporate fare restrictions can conflict with premium upsell logic.
- Inventory protection and revenue targets create hard constraints.
- Ancillary, loyalty, cargo, and cabin pricing interact rather than optimize independently.

Quantum algorithms such as QAOA can represent these decision interactions as an Ising Hamiltonian and sample candidate portfolios from a quantum circuit. In the near term, the realistic workflow is hybrid: classical preprocessing and calibration, quantum sampling for candidate portfolios, then classical validation against business rules.

## What Would Count As Advantage

Avoid using "quantum supremacy" for this business case unless the experiment proves a task that classical computers cannot practically perform. For enterprise pricing, the stronger and more credible goal is "quantum advantage" on a defined workload.

| Criterion | Classical baseline | Quantum/hybrid candidate |
| --- | --- | --- |
| Objective quality | Best uplift found by MILP, simulated annealing, genetic algorithms, or local search | Best uplift found by QAOA/hybrid sampling |
| Runtime | Time to feasible and time to best-known solution | Queue time separated from solve time, plus total wall time |
| Constraint quality | Violations and repair cost | Violations and repair cost |
| Stability | Sensitivity to input changes | Sensitivity to shots, backend noise, and parameters |
| Business value | Revenue/profit uplift under holdout simulation | Same holdout simulation |

The business claim should be: "For this class of constrained pricing portfolio problems, the Qiskit/IBM Quantum workflow found equal or better feasible portfolios under the agreed benchmark protocol." That is much easier to defend than a broad claim of quantum supremacy.

## Repository Demonstrator

The file `src/pricing_optimization/quantum_pricing.py` contains:

- A Delta-inspired set of pricing decisions.
- A classical exhaustive optimizer for the small pilot case.
- A QUBO matrix builder.
- A Qiskit Ising Hamiltonian builder.

The file `src/pricing_optimization/ticket_api.py` contains:

- A REST API client for ticket offer ingestion.
- A SerpApi Google Flights client using `engine=google_flights` and `include_airlines=DL`.
- A parser for route/cabin/date/current-price/demand/elasticity records.
- A parser for SerpApi `best_flights`, `other_flights`, and `price_insights`.
- A converter from API offers into candidate ticket prices.
- A one-price-per-ticket QUBO formulation.

The file `src/pricing_optimization/ibm_runtime_runner.py` contains:

- An optional IBM Quantum Runtime submission path.
- A shallow QAOA circuit built from the same pricing Hamiltonian.
- A backend selector, defaulting to `ibm_brisbane`.

Run the local baseline:

```powershell
python -m src.pricing_optimization.quantum_pricing
```

Run the SerpApi ticket pricing sample:

```powershell
python -m src.pricing_optimization.ticket_api
```

For live SerpApi, configure:

```powershell
$env:SERPAPI_API_KEY = "YOUR_SERPAPI_KEY"
$env:SERPAPI_DEPARTURE_ID = "ATL"
$env:SERPAPI_ARRIVAL_ID = "LAX"
$env:SERPAPI_OUTBOUND_DATE = "2026-07-15"
$env:SERPAPI_TRAVEL_CLASS = "1"
```

For a different real API, configure:

```powershell
$env:TICKET_PRICING_API_BASE_URL = "https://your-api.example.com"
$env:TICKET_PRICING_API_KEY = "YOUR_API_KEY"
$env:TICKET_PRICING_API_OFFERS_PATH = "/offers"
```

Run the IBM hardware smoke test after configuring credentials:

```powershell
$env:IBM_QUANTUM_TOKEN = "YOUR_TOKEN"
python -m src.pricing_optimization.ibm_runtime_runner
```

## Expected Business Output

| Scenario | Best feasible portfolio | Estimated uplift | Runtime | Notes |
| --- | --- | ---: | ---: | --- |
| Classical MILP/heuristic | Selected pricing actions | $XM | X sec | Baseline |
| Qiskit simulator | Selected pricing actions | $XM | X sec | Validates circuit |
| IBM Quantum hardware | Selected pricing actions | $XM | X sec plus queue | Shows hardware feasibility |

The decision to continue should depend on whether quantum/hybrid methods produce better candidate portfolios, faster search, or useful diversity under realistic constraints. If the hardware result only matches or trails classical baselines, the case can still justify continued research if the problem class grows beyond classical exhaustive search and if hybrid search shows promising scaling.

## Next Data Needed For A Real Delta-Style Case

- Route-level revenue by cabin and booking window.
- Fare-class availability and historical price points.
- Demand curves or elasticity estimates by segment.
- Competitor fare snapshots.
- No-show, cancellation, and spoilage rates.
- Corporate contract terms and fare restrictions.
- Loyalty and ancillary attach rates.
- Operational capacity constraints.

With those inputs, the same QUBO structure can be expanded from six binary decisions to hundreds or thousands of discrete pricing choices.
