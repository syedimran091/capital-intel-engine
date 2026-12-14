# Capital Intelligence Engine

Founders waste hours piecing together who a fund is, what stage it writes cheques at and how big they are, from five different websites that half-disagree with each other. This service collects those pages, pulls out the facts, and keeps **every value linked to the page it came from**, so when two sites disagree on a cheque size you can see both and decide.

```
POST /sources        queue URLs (via Kafka when enabled, straight to Celery otherwise)
GET  /investors/{id} merged profile: each field has a value, a confidence and its source URLs
GET  /search?q=...   semantic search over profiles (pgvector)
```

## How it works

```mermaid
flowchart LR
    L[Lambda<br/>nightly seeds] -->|POST /sources| A[FastAPI]
    A -->|cie.sources.discovered| K[(Kafka)]
    K --> C[Consumer<br/>dedupe + Source row]
    C -->|task| R[(Redis)]
    R --> W[Celery workers]
    W -->|fetch + clean HTML| W
    W -->|structured output| LLM[LLM<br/>OpenAI / Claude / Gemini / Ollama]
    W -->|facts + provenance<br/>embeddings| P[(Postgres + pgvector)]
    A --> P
```

1. **Discovery.** URLs land on a Kafka topic. The consumer upserts a `Source` row (so the same URL twice is one row) and hands the job to Celery. Kafka in front means discovery and processing scale separately, and I can replay the topic after a bad deploy.
2. **Fetch + clean.** `httpx` + BeautifulSoup, scripts/nav/footer stripped, capped at 40k chars. A content hash means an unchanged page isn't re-extracted.
3. **Extract.** LangChain `with_structured_output` forces the model to return a Pydantic `ExtractedPage`. The prompt tells it to leave fields null rather than guess, a wrong cheque size is worse than a missing one. Without an API key, a small rule-based parser takes over so the whole pipeline still runs offline and in CI.
4. **Merge with provenance.** Each value is a `Fact(field, value, source, confidence)`. For a single-value field the winner is: most independent sources → higher confidence → most recent. List fields (sectors, portfolio) keep everything, ranked by how many sources back each item.
5. **Embed + summarise.** Profile text is embedded (local Hugging Face `all-MiniLM-L6-v2`, or a hashing embedder in tests) into a pgvector column. The summary prompt only gets the resolved facts and must cite `[n]` after each claim.

## Run it

```bash
cp .env.example .env            # add an OPENAI_API_KEY, or set LLM_PROVIDER=ollama
docker compose up --build
curl -X POST localhost:8000/sources -H 'content-type: application/json' \
     -d '{"urls": ["https://example-fund.com/about"]}'
curl 'localhost:8000/search?q=seed+fintech+hyderabad'
```

Tests (no Docker needed, uses SQLite + fake LLM):

```bash
pip install -e ".[dev]" && pytest -q
# against real Postgres + pgvector:
TEST_DATABASE_URL=postgresql+psycopg://cie:cie@localhost:5432/cie pytest -q
```

CI runs the suite on both SQLite and a pgvector service container, then builds the image, pushes to ECR and rolls it out to EKS.

## Deploy (AWS)

`deploy/terraform` creates the VPC, EKS (managed node group), RDS Postgres 16, ElastiCache Redis, MSK Serverless (IAM auth), ECR, and an EventBridge → Lambda job that re-queues seed URLs nightly.
`deploy/k8s` has the API (Deployment + HPA + ALB Ingress), Celery workers (scaled on queue length with KEDA) and the Kafka consumer.

```bash
cd deploy/terraform && terraform init && terraform apply
aws eks update-kubeconfig --name cie
kubectl apply -k deploy/k8s
```

## Things I'd do next

- Per-domain rate limits and robots.txt checks in the fetcher.
- A review queue for low-confidence conflicts instead of auto-picking a winner.
- Hybrid search (BM25 + vector), exact fund names don't embed well.
