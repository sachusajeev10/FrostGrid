# FrostGrid — The Winter Festival Energy Resilience Twin

> **Predict. Stress-test. Optimise. Recover.**

FrostGrid is a weather-aware digital twin, constrained microgrid optimiser, and energy-resilience decision-support platform for temporary winter festivals and Christmas markets.

> **Disclaimer:** All initial datasets are **synthetic** (`SYNTHETIC_ASSUMPTION` / `SIMULATED_RESULT`). FrostGrid is a **decision-support simulation prototype**—it is **not** a certified electrical safety system, protection relay, or physical microgrid controller. Do not claim real-world predictive accuracy from synthetic runs.

---

## Completed Stages (1–10)
| Stage | Deliverable | Key Files |
|---|---|---|
| 1. Architecture | Layered architecture, ADRs, data flow | [architecture.md](docs/) / `backend/src/frostgrid/` |
| 2. Festival Config | 5 zones, 12 loads, 20 relationships, Pydantic v2 validation | `config/festival_config.json`, `schemas/festival.py`, [assumptions.md](docs/assumptions.md) |
| 3. Simulation Engine | 8 deterministic physics modules (`96 × 15 min`, `|r| ≤ 1e-14 kW`) | `models/*`, `engine/microgrid.py`, `engine/simulation.py` |
| 4. Optimisation | Sparse SciPy HiGHS LP + post-solve audit + explanations | `engine/optimisation.py`, `schemas/optimisation.py` |
| 5. Digital Twin | FastAPI `/api/v1` + React/TS/SVG/Recharts control centre | `api/v1/*`, `frontend/src/components/*` |
| 6. Crisis Simulation | 6 isolated crisis presets + SHA-256 baseline proof | `engine/scenario.py`, `CrisisRecoveryLab.tsx` |
| 7. Recovery Engine | Ranked vulnerable zones + ramp-safe priority timeline | `engine/recovery.py` |
| 8. Resilience Passport | 8-dimension non-double-counted score + Baseline vs Improved | `services/resilience.py`, `ResiliencePassportView.tsx` |
| 9. AWS IaC | SAM template (8 AWS services), Lambda Dockerfile, Amplify spec | `infra/`, `lambda_handler.py`, `services/storage.py`, [aws_deployment.md](docs/aws_deployment.md) |
| 10. Presentation | Verified deck, 4-min demo script & judge Q&A playbook | [presentation.md](docs/presentation.md) |

---

## Verified Test & Build Status
- **Backend tests:** `pytest backend/tests` → **`58 passed in 6.68s`**
- **Python lint:** `ruff check backend/src backend/tests` → **`All checks passed!`**
- **Frontend typecheck:** `npm run typecheck` → **`0 errors`**
- **Frontend production build:** `npm run build` → **`✓ built in 11.08s`**
- **AWS SAM YAML syntax:** `infra/template.yaml` & `infra/amplify.yml` → **Valid** *(live `sam deploy` not yet executed in an AWS account)*

---

## Quickstart (Local Development)

### 1. Start the FastAPI Backend (`http://127.0.0.1:8100`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
uvicorn frostgrid.main:app --reload --port 8100
```

### 2. Start the React Digital Twin (`http://localhost:5173`)
```powershell
cd frontend
npm install
npm run dev
```

*(Note: Port `8100` is used as the local default because some Windows machines reserve `7988–8087` via Hyper-V/WinNAT. For AWS serverless deployment instructions, see [docs/aws_deployment.md](docs/aws_deployment.md). For the judge presentation and live demo script, see [docs/presentation.md](docs/presentation.md).)*

---

## AI Tools Disclosure
In accordance with the hackathon rules (*"You can use AI coding tools. List the ones you used in your writeup"*), the following AI tool(s) were used during development:
- **Google Antigravity** (AI coding assistant) — used to assist with architecture drafting, modular implementation, Pydantic schema generation, unit/integration test scaffolding, code review, documentation, and local troubleshooting. All design decisions, reviews, and submission work were directed by the project author.
- *(Add any other AI tools you personally used here before submitting.)*

---

## Open-Source Credits & Licenses
- **Backend & Simulation:** Python (PSF), FastAPI (MIT), Pydantic (MIT), NumPy (BSD-3-Clause), Pandas (BSD-3-Clause), SciPy (BSD-3-Clause), Uvicorn (BSD-3-Clause), Mangum (MIT, optional AWS), Boto3 (Apache-2.0, optional AWS), Pytest (MIT), Ruff (MIT), HTTPX (BSD-3-Clause).
- **Frontend:** React (MIT), TypeScript (Apache-2.0), Vite (MIT), Tailwind CSS (MIT), Recharts (MIT), Lucide React (ISC).
