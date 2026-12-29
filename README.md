# LeaseGuard — Contract, Lease & Offer-Letter Red-Flag Reviewer

[![CI](https://github.com/Shivang244/leaseguard/actions/workflows/ci.yml/badge.svg)](https://github.com/Shivang244/leaseguard/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![AWS](https://img.shields.io/badge/AWS-Event--Driven%20Stack-orange.svg)](infra/)
[![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC.svg)](infra/)

**Upload any apartment lease, job offer letter, or freelance NDA and get clickable red-flag highlights directly on the PDF**, plain-English risk explanations, and ready-to-send negotiation rewrites—built on a **zero-retention, event-driven AWS architecture** provisioned reproducibly with **Terraform**.

![LeaseGuard — PDF Red-Flag Review](docs/screenshots/02-lease-review.png)

---

## AWS Architecture (Terraform IaC)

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
    SFN --> L2["Lambda (Risk Analyzer)<br/>Gemini / Bedrock"]
    L2 --> DDB[("DynamoDB (24h TTL)")]
    L1 <--> DDB
```

| AWS Service | Role in LeaseGuard | Key Design Choice |
| :--- | :--- | :--- |
| **CloudFront + S3 (OAC)** | Private SPA hosting + encrypted ephemeral PDF vault | Public bucket blocked; 24h Lifecycle purge |
| **API Gateway + Lambda** | Presigned upload URLs, review CRUD, LLM risk task | HTTP API + presigned PUT bypasses payload limits |
| **SQS + DLQ** | Buffers S3 upload events; isolates failing PDFs after 3 retries | `WaitTimeSeconds=20` long polling cuts empty receives |
| **EC2 (`t3.micro`)** | Dockerized `PyMuPDF` + `Tesseract` OCR worker | Outbound-only SG in public subnet (no NAT Gateway overhead) |
| **Step Functions** | Orchestrates extraction → risk scoring with retries & `MarkFailed` | Compact 6-state workflow for low latency |
| **DynamoDB** | Review state, clause flags, scores + 24h TTL | Provisioned capacity + owner GSI |
| **Cognito** | Optional sign-in alongside instant guest mode | Zero friction for live demos |
| **CloudWatch + Budgets** | Structured logs, DLQ depth alarm & billing alerts | 7-day log retention cap |

> **Pluggable Providers:** LeaseGuard runs **Gemini `gemini-3.1-flash-lite`** + **`PyMuPDF`/`Tesseract`** by default behind clean provider interfaces so deployments can swap to **Amazon Bedrock** and **Amazon Textract** via configuration.

See [`docs/architecture.html`](docs/architecture.html) for the interactive visual blueprint (includes a **Monthly Usage & Scale Estimator**).

---

## Screenshots

| Upload & One-Click Sample Contracts | SWE Offer Letter Red-Flag Highlights |
| :---: | :---: |
| ![Upload View](docs/screenshots/01-upload.png) | ![Offer Review](docs/screenshots/03-offer-review.png) |

| Ephemeral 24h Review History | Interactive Architecture Blueprint |
| :---: | :---: |
| ![History View](docs/screenshots/04-history.png) | ![Architecture](docs/screenshots/05-architecture.png) |

---

## Quickstart (Local Development)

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

### Deploy & Tear Down on AWS (`ap-south-1`)
```bash
cd infra
cp terraform.tfvars.example terraform.tfvars   # set alert_email
export TF_VAR_gemini_api_key="your-key"

terraform init
terraform validate
terraform apply          # provisions full event-driven AWS stack

# Tear down cleanly when not in use:
terraform destroy
```

---

## Verification & CI

- **Live AWS Round-Trip (`ap-south-1`):** Verified `S3` upload (`24h` lifecycle) → `SQS` `ObjectCreated:Put` event → `PyMuPDF` + live `Gemini 3.1 Flash-Lite` analysis (`88/100`, 5 flags) → `DynamoDB` write/readback (`24h` TTL) → full cleanup + `terraform destroy`. *(UI screenshots were captured against the local gateway + live Gemini API.)*
- **`pytest`**: Extracts normalized bounding boxes `[x0, y0, x1, y1]`, flags traps across all 3 synthetic PDFs, and verifies upload → review → delete API round-trips.
- **`ruff`**: Clean Python linting across `apps/`, `tests/`, and `samples/`.
- **`terraform validate` & `plan`**: Validated locally with Terraform 1.17 + AWS provider v5 (`ap-south-1`, 48 resources planned).
- **`tsc --noEmit && vite build`**: Clean production build with bundled `pdf.js` worker.
- **GitHub Actions CI**: Runs backend lint/tests, frontend build, `terraform fmt/validate`, and EC2 worker Docker build on every push.

---

## License

MIT © 2026 [Shivang Kohli](https://github.com/Shivang244)
