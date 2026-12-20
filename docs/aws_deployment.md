# FrostGrid — AWS Serverless Deployment Architecture & Runbook

> **Scope:** Hackathon MVP serverless deployment using strictly the 8 mandated AWS services plus native CloudWatch logging/alarms and AWS Budgets billing alerts.  
> **Security Rule:** Zero AWS credentials or secrets are ever embedded in frontend code. All data persisted is synthetic/simulated unless explicitly replaced.

---

## 1. Local vs Cloud Architecture Mapping

| Local Dev Component | AWS Production Equivalent | Why This Choice |
|---|---|---|
| Vite dev server (`:5173`) | **AWS Amplify Hosting** | Global HTTPS CDN for built React/TS SPA with CI/CD |
| FastAPI + Uvicorn (`:8000`) | **API Gateway HTTP API v2 + Lambda (Container)** | Stateless serverless HTTPS + solves NumPy/Pandas/SciPy > 250 MB zip limit cleanly |
| Unauthenticated local CORS | **Amazon Cognito JWT Authorizer** | Managed organiser login (PKCE, no client secret in SPA) |
| In-memory Python dict | **Amazon DynamoDB** (`PAY_PER_REQUEST`) | Fast metadata index (`< 4 KB/item`), zero idle cost, TTL auto-expiry |
| Local JSON export | **Amazon S3** (private, AES-256) | Stores full 96-step time-series JSON and exported Passports cheaply |
| Direct synchronous call | **Amazon EventBridge + Worker Lambda** | Offloads heavy batch/scheduled Passport checks cleanly |
| Console/UI alerts | **Amazon SNS** (email topic) | Notifies organisers on critical-load loss, low scores, or Lambda alarms |

---

## 2. Cloud Architecture Diagram

```mermaid
flowchart LR
    USER["Festival Organiser Browser"]
    AMP["AWS Amplify Hosting (React + TS SPA)"]
    COG["Amazon Cognito (User Pool + PKCE JWT)"]
    APIGW["API Gateway HTTP API v2"]
    LAPI["Lambda Container: ApiFunction (FastAPI + Mangum)"]
    EB["Amazon EventBridge (Domain Events + Optional Daily Schedule)"]
    LWRK["Lambda Container: AsyncWorkerFunction"]
    DDB["Amazon DynamoDB (frostgrid-runs single table)"]
    S3["Amazon S3 (Private Encrypted JSON Artifacts)"]
    SNS["Amazon SNS (Resilience & Alarm Emails)"]
    CW["CloudWatch Logs (14d) + Alarms + AWS Budgets"]

    USER -->|HTTPS| AMP
    USER -->|Sign-in / JWT| COG
    USER -->|REST + Bearer JWT| APIGW
    APIGW -->|Validates JWT| COG
    APIGW --> LAPI
    LAPI --> DDB
    LAPI --> S3
    LAPI -->|PutEvents| EB
    EB --> LWRK
    LWRK --> DDB
    LWRK --> S3
    LWRK -->|Alerts| SNS
    LAPI -->|Errors / Logs| CW
    LWRK -->|Errors / Logs| CW
    CW -->|Alarm Actions| SNS
```

---

## 3. Service Responsibilities (Least-Privilege IAM)

| Service | Resource Name | Responsibility | IAM Scope |
|---|---|---|---|
| **Amplify** | `frostgrid-web-<env>` | Hosts `frontend/dist` over HTTPS | Public env vars only (`VITE_API_BASE_URL`, `VITE_COGNITO_*`, `VITE_AWS_REGION`) |
| **Cognito** | `frostgrid-users-<env>` | Email sign-up/sign-in, strong password policy, OAuth2 code+PKCE | App client has `GenerateSecret: false` |
| **API Gateway** | `frostgrid-api-<env>` | `/api/v1/health` public; all other `/api/v1/*` routes JWT-protected | Strict CORS to `FrontendOrigin` + `localhost:5173` |
| **Lambda (API)** | `frostgrid-api-<env>` | Runs `frostgrid.lambda_handler.api_handler` (`1024 MB`, `30 s`) | `DynamoDBCrudPolicy` on table, `s3:Get/PutObject` on bucket `/*`, `sns:Publish` on topic, `events:PutEvents` on default bus |
| **Lambda (Worker)** | `frostgrid-worker-<env>` | Runs `frostgrid.lambda_handler.async_job_handler` (`1536 MB`, `120 s`) | `DynamoDBCrudPolicy` on table, `s3:Get/PutObject` on bucket `/*`, `sns:Publish` on topic |
| **DynamoDB** | `frostgrid-runs-<env>` | Metadata, job status, scores, S3 keys (`PAY_PER_REQUEST`, PITR, SSE, TTL) | Accessed only by Lambdas |
| **S3** | `frostgrid-artifacts-<env>-<acct>` | Full 96-step simulation JSON, scenario runs, Passports (30d expiry) | Public access blocked, AES-256 encrypted |
| **EventBridge** | default bus rules | Async `ScenarioRunRequested` / `ResiliencePassportRequested` + optional daily check (`DISABLED` by default) | Targets `AsyncWorkerFunction` |
| **SNS** | `frostgrid-alerts-<env>` | Email notifications for critical unserved energy, low score, Lambda errors | Subscribes `AlertEmail` |

---

## 4. DynamoDB Single-Table Design (`frostgrid-runs-<env>`)

All items stay well below DynamoDB's 400 KB limit by storing full 96-step time series in S3 and keeping only compact metadata and `s3_key` pointers in DynamoDB.

| Entity | `pk` | `sk` | `gsi1_pk` | `gsi1_sk` | Key Attributes |
|---|---|---|---|---|---|
| **Scenario Run** | `RUN#<job_id>` | `META` | `FESTIVAL#<festival_id>` | `<epoch>#RUN#<job_id>` | `scenario_id`, `baseline_isolated`, `recovered_status`, `critical_unserved_*_kwh`, `s3_key`, `expires_at` |
| **Resilience Passport** | `PASSPORT#<passport_id>` | `SUMMARY` | `FESTIVAL#<festival_id>` | `<epoch>#PASSPORT#<id>` | `baseline_score`, `baseline_grade`, `improved_score`, `score_delta`, `s3_key`, `expires_at` |

- **Billing mode:** `PAY_PER_REQUEST` (zero idle cost).
- **TTL attribute:** `expires_at` (auto-deletes demo records after 30 days).

### S3 Artifact Layout (`frostgrid-artifacts-<env>-<account_id>`)
```text
scenarios/<job_id>/result.json         # Full Baseline vs Disrupted vs Recovered payload
passports/<passport_id>.json           # Complete 8-dimension Resilience Passport report
```
- **Encryption:** `AES256` (SSE-S3) enforced.
- **Public access:** Blocked on all 4 settings; serve downloads via short-lived presigned URLs only.
- **Lifecycle:** Automatic expiration after **30 days**.

---

## 5. Logging, Monitoring & Cost Controls

- **Structured JSON logging:** `lambda_handler.py` logs JSON lines (`event`, `job_id`, `detail_type`, `baseline_score`).
- **CloudWatch Log retention:** **14 days** on both Lambda log groups (prevents unbounded storage cost).
- **CloudWatch Alarms:**
  - `frostgrid-api-errors-<env>` — alerts SNS when API Lambda errors `>= 2` in 5 minutes.
  - `frostgrid-worker-errors-<env>` — alerts SNS on **any** async worker failure (`>= 1`).
- **AWS Budgets (`MonthlyCostBudget`):** Default **`$10/month`** MVP guardrail emailing `AlertEmail` at **80% forecasted** and **100% actual** spend.
- **Cost hygiene:** Daily EventBridge schedule defaults to **`DISABLED`** so idle accounts incur near-$0 cost.

---

## 6. Step-by-Step Deployment Plan

### Prerequisites
- AWS CLI v2 configured (`aws sts get-caller-identity`)
- AWS SAM CLI installed (`sam --version`)
- Docker Desktop running (builds the Lambda container image)

### Steps
1. **Configure SAM parameters:**
   ```powershell
   Copy-Item infra/samconfig.toml.example infra/samconfig.toml
   # Edit AlertEmail and region inside infra/samconfig.toml
   ```
2. **Validate & build the containerised SAM stack:**
   ```powershell
   sam validate --template infra/template.yaml --lint
   sam build --template infra/template.yaml
   ```
3. **Deploy backend infrastructure:**
   ```powershell
   sam deploy --config-file infra/samconfig.toml
   ```
   Confirm the SNS subscription email sent to `AlertEmail`.
4. **Record stack outputs:**
   - `HttpApiUrl`
   - `CognitoUserPoolId`
   - `CognitoClientId`
5. **Deploy frontend via AWS Amplify Hosting:**
   - Connect the Git repository in Amplify Console using [amplify.yml](file:///c:/Users/Lenovo/OneDrive/Desktop/HACKATHON/AMAZON%20WINTER%20HACK/Frostgrid/infra/amplify.yml).
   - Set **public** frontend environment variables (no secrets!):
     - `VITE_API_BASE_URL=<HttpApiUrl>/api/v1`
     - `VITE_COGNITO_USER_POOL_ID=<CognitoUserPoolId>`
     - `VITE_COGNITO_CLIENT_ID=<CognitoClientId>`
     - `VITE_AWS_REGION=<region>`
   - Re-run `sam deploy` with `FrontendOrigin=<Amplify URL>` to tighten CORS and Cognito callback URLs.
6. **Teardown after hackathon (zero ongoing spend):**
   - Empty S3 bucket `frostgrid-artifacts-<env>-<account_id>`.
   - Delete CloudFormation stack: `sam delete --stack-name frostgrid-dev`.

---

## 7. Post-Deployment Verification Checklist

- [ ] `GET <HttpApiUrl>/api/v1/health` returns `200 OK` with prototype disclaimer.
- [ ] `POST <HttpApiUrl>/api/v1/scenarios/run` **without** JWT returns `401 Unauthorized`.
- [ ] Sign in via Cognito User Pool and confirm authenticated calls to `/festival/default`, `/simulations/baseline`, `/optimise`, `/scenarios/run`, and `/resilience/passport` return `200 OK`.
- [ ] Trigger `ResiliencePassportRequested` via EventBridge and confirm:
  - DynamoDB item created (`pk=PASSPORT#...`) with `expires_at` TTL.
  - Encrypted JSON written to S3 under `passports/`.
  - SNS email received when `AlertScoreThreshold` is intentionally raised above baseline score.
- [ ] Confirm CloudWatch log groups show 14-day retention and alarms are in `OK` state.
- [ ] Confirm AWS Budget appears under **Billing → Budgets** with `$10` threshold.
- [ ] Confirm **no** AWS access keys or secret keys appear anywhere inside `frontend/dist/`.
