# A Risk Based Prioritisation Heuristic and Performance Evaluation of Hybrid RSA and ML-KEM Post Quantum Migration in a Simulated Enterprise Environment

**Approved project title:** *A Risk Based Prioritisation Heuristic and Performance Evaluation of Hybrid RSA and ML-KEM Post Quantum Migration in a Simulated Enterprise Environment.*

This repository contains the implementation and experimental artefacts for a simulated enterprise environment comparing an RSA-2048 baseline with a hybrid RSA–ML-KEM key-establishment prototype, alongside a risk-based asset prioritisation model.

> **Research prototype only.** This code is not a production cryptographic protocol and must not be used to protect real systems or data.

## What is included

- `src/` — RSA and hybrid handshake prototypes, client/server simulation, asset ranking, migration logic, and benchmark harness.
- `data/simulated_assets.json` — simulated enterprise asset inventory.
- `results/raw/` — recorded experimental measurements and run metadata.
- `results/figures/` — generated analysis figures.
- `analyse_results.py`, `analyse_network.py` — analysis of in-process handshake, network latency, and throughput measurements.
- `tls/` — C source for a supplementary TLS 1.3 key-exchange benchmark.
- `docker/` — Dockerfiles and Compose configuration for the simulated client/server environment.
- `docs/lab_notebook.md` — reconstructed experimental log and notes about run conditions.

## Experimental measurements

The project keeps these measurements distinct:

1. **In-process handshake time** — measured by `src/benchmark_harness.py`.
2. **Network handshake latency** — measured by the client/server simulation.
3. **Throughput** — completed handshakes per second at configured concurrency.
4. **Supplementary TLS 1.3 handshake benchmark** — a separate OpenSSL-based comparison of the configured TLS key-exchange groups.

Do not combine these into one metric. The analysis scripts distinguish alternating paired sessions from older sequential sessions and condition-specific diagnostic runs. Read `docs/lab_notebook.md` and the analysis-script comments before interpreting or reproducing results.

## Requirements

- Python 3.12 is the environment recorded in the lab notebook.
- Docker and Docker Compose are used for the client/server simulation.
- The Python dependencies are listed in `requirements.txt`.
- The supplementary TLS benchmark requires a C compiler and OpenSSL development headers.

Create and activate a virtual environment from the repository root:

```bash
python3.12 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

On Windows, activate with `venv\\Scripts\\activate`.

## Run the risk model and sensitivity analysis

From the repository root:

```bash
python src/risk_model.py
python src/sensitivity_check.py
python src/weight_sweep_and_random_inventories.py data/simulated_assets.json
```

The baseline risk model uses equal weights for data sensitivity and operational criticality. The sensitivity scripts explore alternative weights; document the rationale for any selected weights in the research report.

## Run the simulated client/server environment

Build and start the containers:

```bash
docker compose -f docker/docker-compose.yml up --build
```

In a second terminal, run the relevant client tests using the options exposed by:

```bash
python src/client_node.py --help
```

Stop the environment with:

```bash
docker compose -f docker/docker-compose.yml down
```

For in-process handshake benchmarks, inspect the available options with:

```bash
python src/benchmark_harness.py --help
```

## Analyse recorded results

From the repository root:

```bash
python analyse_results.py
python analyse_network.py
```

The scripts write figures to `results/figures/`. Existing raw results are retained as research artefacts; do not overwrite or silently discard runs. The lab notebook explains the recorded sessions and their limitations.

## Supplementary TLS benchmark

The TLS benchmark is separate from the Python hybrid RSA–ML-KEM prototype. It uses OpenSSL TLS 1.3 key-exchange groups (for example, `X25519` and `X25519MLKEM768`) and should be reported as a supplementary experiment, not as the same protocol or measurement.

The private key and certificate are intentionally not stored in this repository. Generate local test credentials and compile the benchmark before running it:

```bash
openssl req -x509 -newkey rsa:2048 -keyout tls/key.pem -out tls/cert.pem \\
  -nodes -days 365 -subj "/CN=localhost"
gcc tls/tls_bench.c -o tls/tls_bench -lssl -lcrypto
```

Then follow the usage shown by:

```bash
./tls/tls_bench
```

The local `tls/key.pem`, `tls/cert.pem`, and compiled `tls/tls_bench` are ignored by Git.

## Security and limitations

- The RSA and hybrid exchanges are research simulations, not a standardized or production-ready TLS implementation.
- The hybrid key-combination construction and its security assumptions require careful review and precise citation before making security claims.
- The network server is a simulated threaded implementation; its concurrency and throughput results should be interpreted within that design.
- Use only simulated data. Never commit private keys, credentials, real inventories, personal data, or institutionally restricted material.
- Raw measurements are environment-specific and should be reported with the recorded run conditions and methodological limitations.

## Reproducibility

Preserve the raw CSV files and metadata. Record the software versions, host conditions, command-line arguments, and session tags for any new run. Do not present an isolated run as a general performance claim.

## Licensing

No open-source licence is included. Add one only after confirming that you have permission to license the code and any material owned by your institution or collaborators.

## Research Documentation

The reviewed research chapters are available in [`docs/chapters/`](docs/chapters/).

The directory contains:

- Chapter 1 — Introduction
- Chapter 2 — Literature Review
- Chapter 3 — Methodology and System Design
- Chapter 4 — Results and Discussion
- Chapter 5 — Summary, Conclusion and Recommendations
- References and Appendix

The documents are maintained in Microsoft Word (`.docx`) format.
