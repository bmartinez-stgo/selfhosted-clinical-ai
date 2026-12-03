# Self-hosted clinical AI: laboratory extraction and autoimmune diagnostic support

A self-hosted, open-source platform that extracts structured results from laboratory report PDFs and produces a ranked differential diagnosis for autoimmune disease. It runs entirely on consumer GPUs inside a Kubernetes (K3s) cluster: no patient data leaves the cluster and no cloud inference API is used.

This repository is the reproducibility artifact for the article *Clinical artificial intelligence without the cloud for laboratory report extraction and autoimmune diagnostic support on consumer hardware*, which evaluates the platform in two studies: laboratory-report extraction accuracy (150 synthetic reports) and autoimmune diagnostic concordance (20 published cases). It contains the code, Helm charts, benchmark data, raw model outputs, and scoring scripts **exactly as evaluated**. The platform has continued to evolve separately since the evaluation; those later changes are intentionally not included here.

> **Research use only.** This system has not undergone clinical validation or regulatory review and must not be used for autonomous diagnosis. All laboratory reports in this repository are synthetic. The diagnostic cases come from published, open-access case reports, each cited by DOI/PMCID.

## Contents

- [Reproduce the published results in one minute](#reproduce-the-published-results-in-one-minute)
- [Evaluated configuration](#evaluated-configuration)
- [Architecture](#architecture)
- [Repository layout](#repository-layout)
- [Requirements](#requirements)
- [Deploying the platform](#deploying-the-platform)
- [Running the benchmarks against your own deployment](#running-the-benchmarks-against-your-own-deployment)
- [Regenerating the synthetic corpus](#regenerating-the-synthetic-corpus)
- [License](#license)

## Reproduce the published results in one minute

The raw model outputs of every reported run are committed. The scoring scripts use only the Python standard library, so the metrics can be recomputed on any machine with Python 3.10 or later, without a GPU or a cluster:

```bash
git clone https://github.com/bmartinez-stgo/selfhosted-clinical-ai.git
cd selfhosted-clinical-ai/research/paper
python3 score_extraction.py   # Study 1: writes results/scored_detail.json
python3 aggregate_results.py  # Study 1: writes results/summary.json
python3 score_diagnostic.py   # Study 2: writes results/summary_diagnostic.json
```

Expected output:

| Study | Metric | Value |
|---|---|---|
| 1. Extraction, 150 synthetic reports (final configuration) | Overall F1 | 95.9% |
| 2. Diagnosis, 20 published cases, initial run without RAG | Top-1 / Top-3 | 90% / 95% |
| 2. Diagnosis, final configuration (RAG disabled), repeat run | Top-1 / Top-3 | 85% / 90% |

The difference between the two runs without retrieval comes from non-deterministic sampling (temperature 0.1). The full analysis, including the intermediate configurations, is in [`findings_study1.md`](research/paper/results/findings_study1.md) and [`findings_study2.md`](research/paper/results/findings_study2.md).

## Evaluated configuration

| Component | Value |
|---|---|
| Vision-language model (extraction) | [`reducto/RolmOCR`](https://huggingface.co/reducto/RolmOCR), bfloat16, `--enforce-eager`, max length 8192 |
| Reasoning model (diagnosis) | [`Qwen/Qwen2.5-32B-Instruct-AWQ`](https://huggingface.co/Qwen/Qwen2.5-32B-Instruct-AWQ), 4-bit AWQ, max length 8192, temperature 0.1 |
| Inference server | vLLM (`vllm/vllm-openai`), pinned here to `v0.22.1` (see note below) |
| Retrieval (RAG) | Evaluated, then disabled (`clinicalRagEnabled: "false"`); see Study 2 notes |
| Orchestration | Three-node K3s cluster with three consumer NVIDIA GPUs (24 GB, 24 GB, 11 GB) |

**vLLM version.** During the evaluation both model servers ran the `vllm/vllm-openai:latest` image with `pullPolicy: IfNotPresent`, and the resolved version was not recorded at the time. For `vllm-reasoning`, the image cached on its node, deployed in June 2026 and unchanged through the evaluation, is the v0.22.1 build. For `vllm-server` the exact build could not be recovered; v0.22.1 is pinned for both servers, and RolmOCR runs on it with the configuration in this repository. Later vLLM releases may change throughput or sampling details, so pin this version when reproducing the results.

## Architecture

```
 client ──HTTPS──► gateway (JWT validation, rate limiting, routing)
                     │
                     ├─ /auth ─────────► auth (OAuth2 client credentials, JWT)
                     │
                     ├─ /documents ────► document-reader ──► ai-engine ──► vllm-server [GPU]
                     │                   PDF → images,                     RolmOCR (vision)
                     │                   LOINC normalization,
                     │                   regex over the PDF text layer
                     │                   (Redis job queue)
                     │
                     ├─ /diagnostics ──► ai-diagnostic ───────────────────► vllm-reasoning [GPU]
                     │                   serology flags by LOINC            Qwen2.5-32B-AWQ
                     │                        ┆
                     │                        ┆ disabled by default
                     │                        ▼
                     └─ /rag ──────────► clinical-rag (ChromaDB, sentence-transformer)
```

| Service | Role |
|---|---|
| `gateway` | Single entry point: JWT validation, rate limiting, routing |
| `auth` | OAuth2 client-credentials tokens and an admin UI for API clients |
| `document-reader` | PDF to images (PyMuPDF), LOINC normalization, deterministic date and accession-number extraction, asynchronous jobs through Redis |
| `ai-engine` | Model-execution layer that calls the vision model |
| `vllm-server` | vLLM serving RolmOCR |
| `ai-diagnostic` | Abnormality summary, serology flagging, differential-diagnosis prompt |
| `vllm-reasoning` | vLLM serving Qwen2.5-32B-Instruct-AWQ |
| `clinical-rag` | Store of validated cases (ChromaDB) for retrieval-augmented generation |

## Repository layout

```
services/<name>/            Source code and Dockerfile of each service
charts/<name>/              Helm chart of each service and of both model servers
deploy/
  build-images.sh           Builds and pushes the six service images
  network-policies/         Default-deny NetworkPolicies per namespace
research/paper/
  protocol/methods.md       Study protocol
  datasets/                 Corpus generator, 10 templates, ground truth, 20 cases, benchmark runners
  datasets/corpus/          The 150 synthetic laboratory-report PDFs
  results/raw/              Extraction output for every report (final configuration)
  results/diagnostic_raw/   Diagnostic request/response records per case and run
  results/*.json            Scored results
  results/findings_*.md     Detailed results and analysis of each study
  score_*.py, aggregate_results.py   Scoring scripts
```

## Requirements

### Hardware used in the evaluation

| GPU | VRAM | Runs |
|---|---|---|
| NVIDIA GeForce RTX 3090 | 24 GB | `vllm-server` (RolmOCR) |
| NVIDIA GeForce RTX 3090 | 24 GB | `vllm-reasoning` (Qwen2.5-32B-AWQ) |
| NVIDIA GeForce RTX 2080 Ti | 11 GB | Not used by the evaluated services |

Each GPU is in a separate node of the K3s cluster.

System RAM: `vllm-server` requests 20 Gi (limit 40 Gi) and `vllm-reasoning` requests 16 Gi (limit 32 Gi). Allow roughly 30 GB of disk per model for the Hugging Face cache. A 32B vision-language model does not fit on a single 24 GB GPU even at 4-bit; see the Study 1 notes for the measured limit.

### Cluster prerequisites

- K3s, or any Kubernetes with a `local-path` StorageClass (otherwise override `storageClassName` in each chart)
- NVIDIA drivers, the NVIDIA container toolkit, and a RuntimeClass named `nvidia` (for example, through the NVIDIA GPU Operator or the K3s NVIDIA runtime)
- ingress-nginx
- An image registry reachable from the cluster
- Helm 3
- Optional: cert-manager for TLS, and the Prometheus Operator if you enable `serviceMonitor.enabled`

## Deploying the platform

### 1. Build and push the images

```bash
REGISTRY=ghcr.io/<your-user> ./deploy/build-images.sh   # tags every image as 1.0.0
```

The model servers use the public `vllm/vllm-openai` image.

### 2. Label the GPU nodes

```bash
kubectl label node <vision-node>    workload=large-models
kubectl label node <reasoning-node> gpu=rtx3090
```

To use other labels, override `nodeSelector` in the two model charts.

### 3. Install the charts

Install the model servers first: on first start they download the weights from Hugging Face, which can take a while. Each chart is installed in its own namespace (`cap-prod-<service>`), and the services reach each other through cluster DNS.

```bash
REGISTRY=ghcr.io/<your-user>
DOMAIN=clinical-ai.example.org

helm upgrade --install vllm-server    ./charts/vllm-server    -n cap-prod-vllm-server    --create-namespace
helm upgrade --install vllm-reasoning ./charts/vllm-reasoning -n cap-prod-vllm-reasoning --create-namespace

for svc in document-reader ai-engine ai-diagnostic clinical-rag; do
  helm upgrade --install $svc ./charts/$svc -n cap-prod-$svc --create-namespace \
    --set image.repository=$REGISTRY/$svc
done
```

`auth` needs its secrets on the first install. `usersJson` holds the administrator accounts of the admin UI, with bcrypt-hashed passwords:

```bash
pip install bcrypt
HASH=$(python3 -c "import bcrypt; print(bcrypt.hashpw(b'<admin-password>', bcrypt.gensalt()).decode())")

helm upgrade --install auth ./charts/auth -n cap-prod-auth --create-namespace \
  --set image.repository=$REGISTRY/auth \
  --set auth.tokenSecret="$(openssl rand -hex 32)" \
  --set auth.refreshTokenSecret="$(openssl rand -hex 32)" \
  --set-string auth.usersJson="[{\"username\":\"admin\",\"password\":\"$HASH\",\"roles\":[\"admin\"]}]"
```

Finally, the gateway with your domain. Keep installation-specific values in a `*.local.yaml` file, which git ignores:

```bash
cat > charts/gateway/values.local.yaml <<EOF
ingress:
  host: $DOMAIN
  tls:
    secretName: clinical-ai-tls
EOF

helm upgrade --install gateway ./charts/gateway -n cap-prod-gateway --create-namespace \
  --set image.repository=$REGISTRY/gateway \
  -f charts/gateway/values.local.yaml
```

The ingress requests a certificate from a cert-manager ClusterIssuer named `letsencrypt-prod`. Without cert-manager, set `ingress.tls.enabled=false` or provide the TLS secret yourself.

To restrict traffic between namespaces, apply the policies: `kubectl apply -f deploy/network-policies/`.

### 4. Create an API client

Sign in to the admin UI at `https://$DOMAIN/auth/ui/` with the administrator account and create a client with the `user` role. The `client_secret` is shown only once. The API reference is served at `https://$DOMAIN/auth/ui/api-docs.html`.

## Running the benchmarks against your own deployment

```bash
cd research/paper/datasets
pip install requests
export CLINICAL_AI_BASE_URL=https://$DOMAIN
export RESEARCH_CLIENT_ID=<client_id>
export RESEARCH_CLIENT_SECRET=<client_secret>

python3 run_extraction_benchmark.py                          # Study 1: 150 PDFs through /documents/labs/parse
python3 run_diagnostic_benchmark.py --rag-label without_rag  # Study 2: 20 cases through /diagnostics/diagnose

cd .. && python3 score_extraction.py && python3 aggregate_results.py && python3 score_diagnostic.py
```

Running the benchmarks overwrites the committed results in `results/`. Because the reasoning model samples at a non-zero temperature, repeated runs can differ by one or two cases.

To reproduce the retrieval experiments, enable retrieval in `ai-diagnostic` (`--set-string app.clinicalRagEnabled=true`), seed the case store with `seed_clinical_rag.py`, and run the diagnostic benchmark with `--rag-label with_rag`.

## Regenerating the synthetic corpus

The 150 reports are committed, so this step is optional. Generation uses a fixed random seed and renders HTML templates to PDF with headless Chrome:

```bash
cd research/paper/datasets
pip install jinja2
python3 generate_corpus.py   # requires google-chrome on PATH
```

Patient names, identifiers, laboratory names, and values in the corpus are synthetic.

## License

Apache License 2.0. See [LICENSE](LICENSE).
