# FrostGrid — Technical Hackathon Presentation Deck & Demo Script

> **Project:** FrostGrid — *The Winter Festival Energy Resilience Twin*  
> **Tagline:** *Predict. Stress-test. Optimise. Recover.*  
> **Honest Scope Notice:** Decision-support simulation prototype built on **synthetic data** (`SYNTHETIC_ASSUMPTION` / `SIMULATED_RESULT`). **Not** a certified electrical safety system, protection relay, or physical microgrid controller.

---

## Slide 1 — The Winter Festival Energy Problem
- Temporary Christmas markets rely on mobile diesel/HVO generators, limited solar PV, and temporary battery containers to power heating, food stalls, lighting, stages, and **life-safety infrastructure**.
- Demand spikes violently in sub-zero weather just as short winter daylight shrinks solar output.
- One evening generator failure or cold wave threatens **emergency lighting, CCTV/radio comms, and perishable cold-chain refrigeration** (`25.0 kW` critical peak inside our `170.0 kW` nameplate market).
- **The cost of finding out live:** unsafe dark walkways, spoiled food, halted stalls, and ad-hoc emergency generator scrambles.

---

## Slide 2 — Why Conventional Monitoring Is Insufficient
- Rental genset portals & SCADA dashboards are **reactive**: they tell you fuel level and kW *after* a fault starts—not whether your layout will survive a 5-hour blackout at `18:00`.
- Spreadsheets size equipment for *average* peak kW, missing **15-minute weather × occupancy ramps**, **battery efficiency losses**, **generator restart delays**, and **post-fault restoration order**.
- Conventional tools often lump shed demand together—hiding whether a "curtailment" dropped decorative LEDs or emergency safety lighting.

---

## Slide 3 — FrostGrid's Proposed Solution
A weather-aware, deterministic **Digital Twin + Constrained Microgrid Optimiser** that walks event organisers through the full pre-event resilience lifecycle:

> **Festival Config → Normal Operation → Crisis Stress Test → SciPy LP Optimisation → Priority Recovery → Energy Resilience Passport**

- Models 5 zones, 12 representative loads, 1 generator (`150 kW`), 1 solar PV array (`45 kWp / 40 kW AC`), 1 battery (`240 kWh / 60 kW`, `94%/94%` efficiency), and 1 aggregated bus over **96 × 15-minute intervals (24 h)**.
- Enforces single-bus power balance at **every** interval (`|residual| ≤ 1e-14 kW`).
- **Explicitly separates** `flexible_curtailment_kw` (`DISCRETIONARY` / `FLEXIBLE`) from `essential_unserved_kw` and `critical_unserved_kw`.
- Zero black-box ML where exact physics and linear programming are faster, auditable, and verifiable.

---

## Slide 4 — System Architecture (Clean Separation of Concerns)

```mermaid
flowchart TD
    UI["React + TypeScript Control Centre (SVG + Recharts)"]
    API["FastAPI /api/v1 (Thin REST Layer)"]
    subgraph Core["Pure Python Domain Core (Zero HTTP / AWS deps)"]
        CFG["festival_config.json + Pydantic v2 (frozen=True)"]
        MOD["Weather, Heating, Demand, Solar, Generator, Battery"]
        SIM["96-Step Simulation Engine + Power Balance"]
        OPT["SciPy HiGHS LP + Post-Solve Constraint Audit"]
        SCN["6 Isolated Crisis Scenarios (SHA-256 hash proof)"]
        REC["Priority-Based Restoration Engine"]
        PAS["8-Dimension Resilience Passport"]
    end
    AWS["AWS Serverless IaC (Amplify, API GW, Lambda, DynamoDB, S3, Cognito, EventBridge, SNS)"]

    UI --> API
    API --> CFG
    API --> SIM
    API --> OPT
    API --> SCN
    API --> REC
    API --> PAS
    API -.packaged via Docker + Mangum.-> AWS
```

- **Verification status (executed locally):**
  - `pytest backend/tests` → **`58 passed in 6.68s`**
  - `ruff check backend/src backend/tests` → **`All checks passed!`**
  - `npm.cmd run typecheck` → **`0 errors`**
  - `vite build` → **`✓ built in 11.08s`**

---

## Slide 5 — Interactive Digital Twin Demonstration
- **5-Zone Interactive 2D SVG Map:** Zone A (*Heated Visitor Tents*), Zone B (*Food & Beverage*), Zone C (*Decorative Lighting*), Zone D (*Entertainment Stage*), Zone E (*Admin & Safety*). Colour-coded live (`Nominal` / `Curtailed` / `Unserved`).
- **Live SVG Energy-Flow Diagram:** Exact `kW` transfers from `GEN_PRIMARY_01`, `PV_CANOPY_01`, and `BESS_MAIN_01` ↔ `BUS_MAIN_01` → Zones A–E with directional dashes.
- **Asset Inspector & Monitoring:** Click any zone, load, or supply asset to inspect nameplate ratings, temperature sensitivity, fuel proxy, irradiance, and battery SOC (`15%–95%`).
- **96-Step Playback Bar:** Play / Pause / Restart / `1x–4x` / scrubber updating every chart marker, flow badge, and alert in lockstep.
- **Zero fabricated telemetry:** If the backend API is unreachable, the UI shows an explicit error instead of fake live numbers.

---

## Slide 6 — Weather & Generator Failure Scenarios (Isolated Clones)
Every scenario deep-clones the immutable baseline config and proves **`baseline_config_hash_before === baseline_config_hash_after`**:

| Scenario (Post-Review-Fix Results) | Demand (kWh) | Disrupted Flex. Curt. | Disrupted Unserved (Crit.) | LP-Recovered Unserved (Crit.) |
|---|---:|---:|---:|---:|
| Baseline Normal Day | `1,488.8` | `0.0 kWh` | `0.0` (`0.0`) | `0.0` (`0.0`) |
| `COLD_WAVE` (−12 °C, 14–24 h) | `1,728.7` | `61.7 kWh` | `0.0` (`0.0`) | `0.0` (`0.0`) |
| `HEATER_SURGE` (1.75×, 15–22:30 h) | `1,603.4` | `22.1 kWh` | `0.0` (`0.0`) | `0.0` (`0.0`) |
| `GENERATOR_FAILURE` (0%, 17–22 h + 15 m restart lag) | `1,488.8` | `305.1 kWh` | **`377.1` (`106.9`)** | **`199.5` (`0.0`)** |
| `COMPOUND_CRISIS` (all 5 shocks simultaneously) | `1,745.2` | `316.5 kWh` | **`80.0` (`0.0`)** | **`0.0` (`0.0`)** |

*(Note: `GENERATOR_FAILURE` enforces our 15-minute post-outage `startup_delay_steps` lag—so effective outage extends to 22:15!)*

---

## Slide 7 — Constrained Optimisation Algorithm (SciPy HiGHS LP)
- **Variables (`1,632` continuous across 96 steps):** generator output `g[t]`, utilised PV `pv[t]`, battery charge/discharge `ch[t]`/`dis[t]`, stored energy `E[t]`, flexible curtailment `flex_curt[t,l]`, unserved load `unserved[t,l]`.
- **Objective (minimise weighted synthetic cost):**
  `Fuel + Battery Wear (0.04/kWh) + Tiered Shortage Penalties (DISC 1.5 < FLEX 15 < ESS 150 < CRIT 1500 /kWh) + Reserve Shortfall`
- **Hard physical constraints:** Power balance, generator capacity & availability, PV availability, battery power & SOC window (`15%–95%`), directional efficiency (`94% / 94%`), bus thermal limit (`200 kW`), and optional `strict_critical_protection` (returns `INFEASIBLE` honestly if physically impossible!).
- **Independent post-solve audit:** Independently checks residuals, SOC bounds, limits, and `ch[t] · dis[t] == 0`—**never** claims `OPTIMAL` if any constraint fails.

---

## Slide 8 — Priority-Based Recovery Simulation
- **Ranked Vulnerable Zones (`GENERATOR_FAILURE`):** Zone E (*Admin & Safety*) flagged **`CRITICAL`** (`56.8 kWh` critical loss in rule-based baseline; `L11` & `L12`).
- **Ramp-Safe Load Restoration Timeline (`22:15` onward):**
  - Restores impacted loads strictly in priority order: **`P1 CRITICAL → P2 ESSENTIAL → P3 FLEXIBLE → P4 DISCRETIONARY`**.
  - Uses **start-of-step battery energy**, tracks other committed loads accurately (no double-counting), enforces the **`10 kW` reserve buffer** for non-critical loads, and verifies bus thermal cap so restoration never causes secondary trips.
  - Sequences all **`12 / 12`** impacted loads cleanly starting **`22:15`** once the generator restarts after its 15-minute startup delay.

---

## Slide 9 — Measurable Before-and-After Results (`SIMULATED_RESULT`)

### A. Evening Generator Failure (`17:00–22:00` + 15-min Restart Delay)
| Metric | Disrupted (`RULE_BASED`) | Recovered (`OPTIMISED_LP`) | Measured Improvement |
|---|---:|---:|---:|
| **Critical Load Coverage** | **`77.3%`** | **`100.0%`** | **`+22.7%` (+106.9 kWh saved)** |
| Essential Unserved Energy | `270.1 kWh` | `199.5 kWh` | **`−70.6 kWh`** |
| Total Unserved Energy | `377.1 kWh` | `199.5 kWh` | **`−177.5 kWh` (−47.1%)** |
| Pre-Charge Buffer Built | `0.0 kWh` | **`76.6 kWh` (SOC → `95%`)** | Automatic foresight pre-charge |
| Max Power Balance Residual | `2.84 × 10⁻¹⁴ kW` | `5.68 × 10⁻¹⁴ kW` | Verified exact |

### B. Compound Simultaneous Crisis (Cold Wave + Heater Surge + Derate + BESS Loss + Storm)
- **Essential unserved energy:** **`80.0 kWh` → `0.0 kWh` (`100%` eliminated!)**
- **Flexible curtailment:** **`316.5 kWh` → `288.6 kWh` (`−27.9 kWh`)**

### C. Energy Resilience Passport (`FG-PASSPORT-FROSTGRID_DEMO_XMAS_MARKET_01-5EF8159A`)
**Proposed upgrade on cloned config:** Generator `150 → 180 kW`, BESS `240 → 360 kWh` (`60 → 80 kW`), Pre-event SOC `65% → 90%`.

| Metric | Baseline | Improved | Delta |
|---|---:|---:|---:|
| **Overall Resilience Score** | **`84.9 / 100` (B)** | **`89.3 / 100` (B)** | **`+4.4 pts`** |
| Total Unserved Energy dim. (Compound) | `77.1` (`80.0 kWh`) | **`98.6` (`4.9 kWh`)** | **`+21.5 pts`** |
| Generator Failure dim. (5 h outage, RB) | `57.4` | **`62.3`** | **`+4.8 pts`** |
| Weather Stress dim. (Cold + Solar) | `97.5` | **`100.0`** | **`+2.5 pts`** |
| Battery Autonomy (at `25 kW` critical peak) | `4.51 h` | **`10.15 h`** | **`+5.64 h`** |
| Zone-Level Vulnerability dim. | `47.0` | `47.0` | Honest flag: needs N+1 genset! |

---

## Slide 10 — AWS Serverless Architecture (`infra/template.yaml`)
- **8 mandated AWS services (IaC complete, ready to deploy; not yet live-deployed):**
  - **AWS Amplify** — React/TS SPA hosting (`VITE_*` public config only, zero secrets).
  - **Amazon Cognito** — organiser authentication (PKCE SPA client, no secret).
  - **Amazon API Gateway (HTTP API v2)** — JWT authorizer, CORS, throttling (`10 req/s`, burst `20`).
  - **AWS Lambda (Container, Python 3.12)** — `ApiFunction` (FastAPI + Mangum) & `AsyncWorkerFunction` (solves NumPy/Pandas/SciPy > 250 MB zip limit cleanly).
  - **Amazon DynamoDB** — `PAY_PER_REQUEST` single-table metadata (`< 4 KB/item`, `Decimal` numerics, 30-day TTL).
  - **Amazon S3** — private AES-256 encrypted JSON artifacts (30-day lifecycle expiry).
  - **Amazon EventBridge** — async job routing + optional daily pre-event resilience checks (`DISABLED` by default).
  - **Amazon SNS** — email alerts on critical-load loss, low Passport score, and CloudWatch alarms.
- **Cost & observability guardrails:** 14-day CloudWatch log retention, error alarms, least-privilege IAM per Lambda, **`$10/month` AWS Budgets** billing alert.

---

## Slide 11 — Innovation & Future Impact
1. **N-1 Fault-Timing Sweep + Rolling-Horizon MPC:** Removes oracle foresight by sweeping a 3–5 h outage across all 24 start hours to find the exact minimum blind standby SOC.
2. **Linearised Tent Thermal-Inertia Model (RC ODE):** Treats heated canvas tents as virtual energy storage (`T_in >= 12 °C`) to shave cold-wave peaks without buying extra hardware.
3. **3-Phase Feeder Ampacity & Meter-CSV Calibration Loop:** Catches per-zone `63 A / 125 A` breaker trips and compares synthetic demand predictions directly against real uploaded event meter logs (`MAE` / `RMSE`).

---

## Live 4-Minute Demonstration Script

1. **0:00–0:40 — Problem & Baseline Twin (`Digital Twin` tab):**
   - Start at peak evening `20:15` (`142.6 kW` demand, **`95.1%`** generator utilization!).
   - Point to the **`Synthetic Data · Simulated Result`** badge and **`VERIFIED |r| ≤ 1.4e-14 kW`** KPI.
   - Click **Zone E (*Admin & Safety*)** and **Battery BESS** to show live Inspector specs.
   - Hit **Play** (`4x`) for 3 seconds showing directional energy flow and solar midday bump.
2. **0:40–1:40 — Break It (`Crisis & Recovery Lab` tab):**
   - Select **`Primary Generator Failure (17:00–22:00)`** → click **Run Stress Test & Recovery**.
   - Point to **`Baseline Isolation Verified`** (SHA-256 hash match).
   - Call out **Disrupted vs Recovered**: `77.3% → 100.0%` critical coverage, `377.1 → 199.5 kWh` unserved, `76.6 kWh` LP pre-charge.
   - Click **DISRUPTED →** to flash Zone E **red** on the 5-zone SVG map, then switch back to **RECOVERED →** to turn Zone E **green**.
3. **1:40–2:30 — Priority Recovery Timeline:**
   - Scroll to **Vulnerable Zones** (Zone E `CRITICAL`, `56.8 kWh`) and **Priority-Based Load Restoration Timeline** (`P1 CRITICAL → P2 ESSENTIAL → P3 FLEXIBLE → P4 DISCRETIONARY`, starting `22:15` after the 15-min restart delay).
4. **2:30–3:30 — Resilience Passport (`Resilience Passport` tab):**
   - Click **Generate Energy Resilience Passport**.
   - Highlight the unmistakable **NOT an electrical safety certification** notice.
   - Show the **RadarChart** (`84.9 → 89.3`), exact formulas/limitations table, and honestly point out why **Zone-Level Vulnerability stays `47.0`** (battery expansion alone can't replace an N+1 standby genset during a 5-hour blind outage!).
   - Mention **Export JSON** & **Print Report**.
5. **3:30–4:00 — AWS Architecture & Close:**
   - Briefly show `infra/template.yaml` + `docs/aws_deployment.md` (note honestly: IaC verified locally; live deploy pending AWS credentials).
   - Close with: *"FrostGrid turns temporary winter festival power planning from guesswork into an auditable, power-balanced resilience test."*

---

## Anticipated Technical Judge Questions & Honest Answers

1. **"How did your LP know the generator would fail at 17:00 to pre-charge at 15:30?"**
   - *Answer:* Great catch—the current LP has 24-hour foresight for a **pre-event contingency scenario**, so it computes the *upper bound* on what pre-charging can rescue (telling organisers: *"Hold ≥ 95% SOC before 17:00 peak"*). Our #1 roadmap upgrade is a 24-hour N-1 rolling-horizon MPC sweep that removes foresight completely.
2. **"Why is your generator fuel slightly higher on a normal day under LP than rule-based?"**
   - *Answer:* Because it's a continuous LP (ADR-03) without binary on/off commitment variables, post-solve accounting adds `3.0 L/h` no-load fuel when the generator idles lightly overnight, even though LP produced `2.22 kWh` *less* energy and cut battery cycling by `29.5 kWh`.
3. **"Is any of this real festival data?"**
   - *Answer:* No—every dataset is explicitly tagged `SYNTHETIC_ASSUMPTION` or `SIMULATED_RESULT` in code, API payloads, and UI. We do not claim real-world predictive accuracy yet; our roadmap adds a calibrated CSV meter ingestion endpoint.
4. **"Why single-bus active power instead of AC three-phase power flow?"**
   - *Answer:* Appropriate scope for a pre-event hackathon decision-support tool: it guarantees transparent, verifiable power balance (`~1e-14 kW` residual) and fast HiGHS solves (`< 100 ms`). Reactive power, voltage drop, and breaker ampacity are explicitly disclosed as out of scope today.
5. **"Why didn't the Improved Resilience Passport jump to Grade A (95+)?"**
   - *Answer:* Honest math! Even with `180 kW` gen and `360 kWh` BESS at `90%` SOC, a 5-hour outage of the *single* primary generator under blind rule-based operation still runs out of energy for essential/critical peak loads—proving why an **N+1 standby genset** matters, not just a bigger battery.
6. **"Is your AWS architecture actually live right now?"**
   - *Answer:* No—be upfront immediately. The complete SAM IaC template, Lambda container Dockerfile, Mangum handler, DynamoDB/S3/SNS storage port, Amplify spec, and local tests are complete and validated, and ready to deploy with `sam build && sam deploy` once pointed at an AWS account.
7. **"Why a Lambda container image instead of a zip package?"**
   - *Answer:* NumPy + Pandas + SciPy exceed Lambda's 250 MB unzipped deployment zip limit; a slim Python 3.12 container image handles them cleanly with zero brittle dependency stripping.
