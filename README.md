# Quantum Pricing Optimization Business Case

This project demonstrates a pricing optimization business case for an airline using Qiskit and IBM Quantum hardware. It compares a classical pricing optimization workflow against a quantum-enhanced approach using a public airline revenue context.

## Objective

- Build a pricing optimization model with airline revenue context.
- Compare classical optimization results to a quantum formulation.
- Use IBM Quantum backends via Qiskit and IBM Quantum Runtime.
- Show where quantum computing may provide business value in constrained pricing portfolio optimization.

## Project Structure

- `src/pricing_optimization/` - core pricing optimization code.
- `notebooks/` - exploratory notebooks.
- `docs/` - supporting business case and model documentation.
- `tests/` - unit tests.
- `requirements.txt` - Python package dependencies.

## Setup

1. Create a Python virtual environment.
2. Install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

3. Configure IBM Quantum credentials when you want to submit a real hardware smoke test.

```powershell
$env:IBM_QUANTUM_TOKEN = "YOUR_IBM_QUANTUM_API_TOKEN"
```

## Usage

Run the local pricing optimization scenario:

```powershell
python -m src.pricing_optimization.quantum_pricing
```

Run the SerpApi Google Flights Delta ticket price optimization sample:

```powershell
python -m src.pricing_optimization.ticket_api
```

Connect live SerpApi Google Flights by setting:

```powershell
$env:SERPAPI_API_KEY = "YOUR_SERPAPI_KEY"
$env:SERPAPI_DEPARTURE_ID = "ATL"
$env:SERPAPI_ARRIVAL_ID = "LAX"
$env:SERPAPI_OUTBOUND_DATE = "2026-07-15"
$env:SERPAPI_TRAVEL_CLASS = "1"
python -m src.pricing_optimization.ticket_api
```

The SerpApi adapter calls `https://serpapi.com/search` with `engine=google_flights` and `include_airlines=DL`.

The focused example enriches `ATL -> LAX` on `2026-07-15` with:

- month and season,
- day of week,
- booking window and days to departure,
- domestic/international route type,
- destination event factor,
- cabin factor,
- competitor average price and competitor price index,
- adjusted demand and elasticity.

Price candidates are market alternatives from SerpApi rather than fixed percentage moves. For each Delta offer, the optimizer uses the current fare, nearby observed Google Flights fares in the same result, and price-insight range values when available. The old percentage grid is only a fallback for non-SerpApi payloads without alternative prices.

Connect a different ticket-pricing API by setting:

```powershell
$env:TICKET_PRICING_API_BASE_URL = "https://your-api.example.com"
$env:TICKET_PRICING_API_KEY = "YOUR_API_KEY"
$env:TICKET_PRICING_API_OFFERS_PATH = "/offers"
```

The API should return JSON with an `offers` list containing `offer_id`, `origin`, `destination`, `departure_date`, `cabin`, `current_price`, `expected_demand`, `elasticity`, and optional `variable_cost`.

Run an IBM Quantum Runtime smoke test:

```powershell
python -m src.pricing_optimization.ibm_runtime_runner
```

Run tests:

```powershell
pytest
```

Read the business case:

```powershell
Get-Content docs\pricing_optimization_business_case.md
```

## Notes

- The included scenario is scaled against public Delta FY2024 figures, not Delta internal data.
- The correct near-term claim is a testable quantum advantage hypothesis, not broad quantum supremacy.
- This project is intended as a business case demonstration, not a production deployment.
