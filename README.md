# LeaseGuard — Contract, Lease & Offer-Letter Red-Flag Reviewer

[![CI](https://github.com/Shivang244/leaseguard/actions/workflows/ci.yml/badge.svg)](https://github.com/Shivang244/leaseguard/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![AWS Free-Tier](https://img.shields.io/badge/AWS-Free--Tier%20%240-orange.svg)](infra/)
[![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC.svg)](infra/)

**Upload any apartment lease, job offer letter, or freelance NDA and get clickable red-flag bounding-box highlights directly on the PDF**, plain-English risk explanations, and ready-to-send negotiation rewrites—built on a **zero-retention, event-driven AWS architecture** designed to run at **`$0.00/mo` on the AWS Free Tier**.

![LeaseGuard — PDF Bounding-Box Red-Flag Review](docs/screenshots/02-lease-review.png)

---

## AWS Architecture (Free-Tier First, Terraform IaC)

```mermaid
flowchart LR
    U["Browser (React + pdf.js)"] -->|"HTTPS SPA"| CF["CloudFront + S3 (OAC)"]
    U -->|"POST /api/uploads"| APIGW["API Gateway HTTP API"]
    APIGW --> L1["Lambda (presign / CRUD)"]
    U -.->|"Presigned PUT (PDF)"| S3["S3 Vault (24h Lifecycle)"]
    S3 -->|"ObjectCreated event"| SQS["SQS Queue + DLQ"]
    SQS -->|"WaitTimeSeconds=20"| EC2["EC2 t3.micro Docker Worker<br/>(PyMuPDF + Tesseract OCR)"]
    EC2 -->|"extracted.json"| S3
    EC2 -->|"StartExecution"| SFN["Step Functions (6 states)"]
    SFN --> L2["Lambda (Risk Analyzer)<br/>Gemini Free-Tier / Bedrock"]
    L2 --> DDB[("DynamoDB (24h TTL)")]
    L1 <--> DDB
```

| AWS Service | Free-Tier Allocation | Role in LeaseGuard | Cost Trap Avoided |
| :--- | :--- | :--- | :--- |
| **CloudFront + S3 (OAC)** | 1 TB/mo · 5 GB S3 | Private SPA hosting + encrypted ephemeral PDF vault | 24h Lifecycle purge prevents storage growth |
| **API Gateway + Lambda** | 1M req/mo Always Free | Presigned upload URLs, review CRUD, LLM risk task | HTTP API + presigned PUT bypasses payload limits |
| **SQS + DLQ** | 1M req/mo Always Free | Buffers S3 upload events; retries poison PDFs 3× | `WaitTimeSeconds=20` long polling avoids empty-poll waste |
| **EC2 (`t3.micro`)** | 750 h/mo (12 mo) | Dockerized `PyMuPDF` + `Tesseract` OCR worker | Public subnet — **no $32/mo NAT Gateway** |
| **Step Functions** | 4,000 trans/mo Always Free | Retries & failure persistence (`MarkFailed`) | Compact workflow = ~666 free reviews/mo |
| **DynamoDB** | 25 GB · 25 RCU/WCU | Review state, clause flags, scores + 24h TTL | Provisioned Free-Tier capacity |
| **Cognito** | 10K+ MAUs Always Free | Optional sign-in alongside instant guest mode | Zero friction for live demos |
| **CloudWatch + Budgets** | Basic logs & alarms | DLQ depth alarm + **`$1.00` billing email alert** | 7-day log retention cap |

> **Why Gemini + PyMuPDF by default?** Amazon Bedrock has no permanent free tier and Textract expires after 3 months (`100` table pages/mo). LeaseGuard defaults to **Gemini `gemini-3.1-flash-lite`** + **`PyMuPDF`/`Tesseract`** behind clean provider interfaces so enterprise deployments can swap to Bedrock/Textract seamlessly.

See [`docs/architecture.html`](docs/architecture.html) for the interactive visual blueprint (includes an **AWS Free-Tier Quota Simulator**).

---

## Screenshots

| Upload & One-Click Sample Contracts | SWE Offer Letter Red-Flag Highlights |
| :---: | :---: |
| ![Upload View](docs/screenshots/01-upload.png) | ![Offer Review](docs/screenshots/03-offer-review.png) |

| Ephemeral 24h Review History | Interactive Architecture Blueprint |
| :---: | :---: |
| ![History View](docs/screenshots/04-history.png) | ![Architecture](docs/screenshots/05-architecture.png) |

---

## Quickstart (Local — `$0`, No AWS Required)

```bash
git clone https://github.com/Shivang244/leaseguard.git
cd leaseguard
cp .env.example .env       # Optional: add GEMINI_API_KEY (falls back to rule engine if blank)

python3 -m venv .venv && source .venv/bin/activate
pip install pymupdf reportlab pydantic fastapi uvicorn httpx boto3 python-multipart python-dotenv pytest ruff

# Generate 3 synthetic demo PDFs
python samples/generate_samples.py

# Build React + pdf.js viewer
cd apps/web && npm ci && npm run build && cd ../..

# Launch local API + Web UI at http://127.0.0.1:8080
PYTHONPATH=. uvicorn apps.api.local_server:app --port 8080
```

### LocalStack (Mirror S3 + SQS + DynamoDB + EC2 Docker Worker)
```bash
docker compose up --build
```

### Deploy & Tear Down on AWS Free Tier (`ap-south-1`)
```bash
cd infra
cp terraform.tfvars.example terraform.tfvars   # set alert_email
export TF_VAR_gemini_api_key="your-key"        # free-tier Gemini key

terraform init
terraform validate
terraform apply          # provisions full stack + $1 Budget alarm

# When finished testing/demoing, keep your bill at $0.00:
terraform destroy
```

---

## Verification & CI

- **Live AWS Round-Trip (`ap-south-1`, torn down after verification for `$0.00` cost):** Verified `S3` upload (`24h` lifecycle) → `SQS` `ObjectCreated:Put` event → `PyMuPDF` + live `Gemini 3.1 Flash-Lite` analysis (`88/100`, 5 flags) → `DynamoDB` write/readback (`24h` TTL) → full cleanup + `terraform destroy`. *(UI screenshots were captured against the local gateway + live Gemini API.)*
- **`pytest`**: Extracts normalized bounding boxes `[x0, y0, x1, y1]`, flags traps across all 3 synthetic PDFs, and verifies upload → review → delete API round-trips.
- **`ruff`**: Clean Python linting across `apps/`, `tests/`, and `samples/`.
- **`terraform validate` & `plan`**: Validated locally with Terraform 1.17 + AWS provider v5 (`ap-south-1`, 48 Free-Tier resources planned; no NAT Gateway).
- **`tsc --noEmit && vite build`**: Clean production build with bundled `pdf.js` worker.
- **GitHub Actions CI**: Runs backend lint/tests, frontend build, `terraform fmt/validate`, and EC2 worker Docker build on every push.

---

## License

MIT © 2026 [Shivang Kohli](https://github.com/Shivang244)
