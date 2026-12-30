# A Risk Based Prioritisation Heuristic and Performance Evaluation of Hybrid RSA and ML-KEM Post Quantum Migration in a Simulated Enterprise Environment

Adam Yakubu and Hafsa Kabir Ahmad, Department of Computer Science, Faculty of Computing, Bayero University Kano.

This repository holds the code, simulated data and raw measurements behind the study. It does two things in a simulated enterprise environment:

1. Ranks eight simulated assets for post quantum migration with a transparent score based on data sensitivity and operational criticality, and tests how the ranking responds to the weights.
2. Measures the cost of a hybrid RSA-2048 and ML-KEM-768 key establishment prototype against an RSA only baseline, using in process timing, network latency, throughput, a step by step breakdown, a diagnosis of the throughput ceiling and a supporting TLS 1.3 benchmark.

> **Research prototype only.** The code is not a production cryptographic protocol. It has no authentication, it is not TLS and it must not be used to protect real systems or data.

## What is included

| Path | Contents |
| --- | --- |
| `src/` | RSA and hybrid handshake prototypes, client and server, asset ranking, migration sequencer, benchmark harness, throughput ceiling tools |
| `data/simulated_assets.json` | The eight simulated assets and their ratings |
| `results/raw/` | Raw measurements and run metadata |
| `results/figures/` | Figures produced by the analysis scripts |
| `analyse_results.py`, `analyse_network.py` | Analysis of in process, latency and throughput results |
| `tls/` | C source and scripts for the supplementary TLS 1.3 benchmark |
| `tools/freq_monitor.sh` | Records processor clock speed and temperature during a run |
| `docker/` | Dockerfiles and Compose file for the client and server containers |
| `docs/lab_notebook.md` | Log of runs, conditions and notes |

## Requirements

* Python 3.12 (the version recorded in the lab notebook)
* Docker and Docker Compose (used for the client and server containers)
* The Python packages in `requirements.txt`
* For the TLS benchmark only: a C compiler and **OpenSSL 3.5 or later**. Older versions, including the OpenSSL 3.0 that ships with Ubuntu 24.04, do not support ML-KEM, so the hybrid group `X25519MLKEM768` cannot be negotiated with them.

From the repository root, create and activate the environment:

```bash
python3.12 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

On Windows, activate with `venv\Scripts\activate`. The Docker experiments were run on Linux.

## 1. Risk model and migration order

```bash
python3 src/risk_model.py
python3 src/migrate_assets.py --assets data/simulated_assets.json --out results/raw/migration_log.csv
python3 src/sensitivity_check.py
python3 src/weight_sweep_and_random_inventories.py data/simulated_assets.json
```

* `risk_model.py` scores and ranks the assets with equal weights (0.5 and 0.5).
* `migrate_assets.py` migrates the assets in ranked order. Each migration is one timed hybrid handshake with new key pairs.
* `sensitivity_check.py` repeats the ranking under five weight splits.
* `weight_sweep_and_random_inventories.py` varies the sensitivity weight from 0.05 to 0.95 and repeats the comparison on 10,000 random inventories.

## 2. Simulated client and server environment

Save the long Compose command as a short form for the commands below:

```bash
C="docker compose -f docker/docker-compose.yml"
$C build
$C up -d server
docker ps
```

The server listens on port 5000 for RSA only handshakes and port 5001 for hybrid handshakes.

### Network latency and throughput

Each run needs a unique `--tag`. Never reuse a tag, because it would overwrite earlier results.

```bash
$C run --rm client python3 client_node.py --test latency --trials 100 --warmup 20 --tag mytag
$C run --rm client python3 client_node.py --test throughput --mode both --concurrency-levels 1,5,10,20 --duration 10 --tag mytag
```

### In process benchmark

Stop the server first so that it does not compete for processor time. This measures the cryptographic work only, with no network.

```bash
$C stop server
python3 src/benchmark_harness.py --mode both --trials 100 --warmup 20 --tag mytag
python3 src/benchmark_harness.py --mode breakdown --trials 100 --warmup 20 --tag breakdown_mytag
```

The `breakdown` mode times each step of the hybrid handshake separately.

### Throughput ceiling diagnosis

Run each server in one terminal and the load client in another. Configurations are written as processes by threads, so `4x5` means four client processes with five threads each.

```bash
# server options
$C run --rm --name null-server server python3 null_server.py
$C run --rm --name mp-server -e RSA_PORT=5200 -e HYBRID_PORT=5201 -e WORKERS=4 server python3 server_node_mp.py

# load client against the null server (no cryptography)
$C run --rm client python3 load_client.py --target null --algo hybrid --host null-server --port 5101 --configs 1x1,1x5,1x10,1x20,4x5 --duration 10 --label null_server --tag ceilingtag

# optional: record processor clock and temperature during a run
./tools/freq_monitor.sh results/raw/freq_ceilingtag.csv
```

Stop and remove everything when finished:

```bash
$C down --remove-orphans
```

## 3. Supplementary TLS 1.3 benchmark

This is a separate experiment and not the same protocol as the Python prototype. TLS 1.3 does not use RSA key transport, so it cannot test the RSA plus ML-KEM combiner. It measures what adding ML-KEM-768 costs in a standard stack, using `X25519`, `X25519MLKEM768` and `MLKEM768`.

Build OpenSSL 3.5 or later into a private folder, then compile the benchmark against it. The commands below assume it is installed in `$HOME/openssl35`.

```bash
P="$HOME/openssl35"
gcc -O2 -Wall -o tls/tls_bench tls/tls_bench.c -I$P/include -L$P/lib -Wl,-rpath,$P/lib -lssl -lcrypto
$P/bin/openssl req -x509 -newkey rsa:2048 -keyout tls/key.pem -out tls/cert.pem -nodes -days 365 -subj "/CN=localhost"
```

Check that it works, then run a full session. The arguments are certificate, key, trials, warmup, output file and the groups to compare.

```bash
./tls/tls_bench tls/cert.pem tls/key.pem 20 5 results/raw/tls_check.csv X25519 X25519MLKEM768 MLKEM768
./tls/run_tls_session.sh s1
```

`run_tls_session.sh` records the machine conditions and then runs the benchmark three times with 1,000 trials each. It refuses to reuse a session label. Set `OPENSSL_PREFIX` if OpenSSL 3.5 is installed somewhere other than `$HOME/openssl35`.

The key and certificate are test credentials generated locally and are not stored in this repository. `tls/key.pem`, `tls/cert.pem` and the compiled `tls/tls_bench` are ignored by Git.

## 4. Analyse the recorded results

```bash
python3 analyse_results.py
python3 analyse_network.py
python3 src/paired_tests.py
python3 src/tls_paired_tests.py
```

Figures are written to `results/figures/`. Keep the raw CSV files and metadata exactly as recorded. Do not overwrite or silently remove runs.

## Reading the results correctly

* In process time, network latency, throughput and the TLS benchmark measure different things. Do not combine them into one number.
* Compare hybrid to RSA only as a ratio within the same method. Absolute times depend on the machine on the day.
* The three confirmatory runs (Confirmation A, B and C) were taken on separate days. The pilot runs, the superseded first null server runs and the other supplementary runs are kept and labelled in `docs/lab_notebook.md` and Appendix A of the project report.
* A routine system update between Confirmation A and Confirmation B changed the kernel, Docker and other packages, so absolute times should not be compared across it.

## Limitations

* The key exchange is an unauthenticated demonstration. It has no signatures or transcript binding, it is not TLS, and its OAEP padding uses the PyCryptodome default hash (SHA-1).
* The security benefit of the hybrid design is a conditional argument and was not measured or audited.
* The eight assets and their ratings are simulated and were assigned by the author.
* All measurements came from one laptop with one container network, so they say nothing about wide area networks or other hardware.
* The server is a simple threaded Python server. Throughput figures describe that design and not a limit of RSA or ML-KEM.

Use simulated data only. Never commit private keys, credentials, real inventories, personal data or restricted material.

## Research Documentation

The reviewed research chapters are available in [`docs/chapters/`](docs/chapters/).

The directory contains Chapters 1–5, together with the references and appendix.

## Licence

- Source code is licensed under the MIT License. See [LICENSE](LICENSE).
- The simulated dataset `data/simulated_assets.json` is licensed under CC BY 4.0. See [DATA-LICENSE](DATA-LICENSE).
- Research chapters and other written materials remain the copyright of their authors unless a separate licence is stated.

## How to Cite

If you use this software or its simulated dataset, please cite the research project as follows:

Yakubu, A., & Ahmad, H. K. (2026). *A Risk Based Prioritisation Heuristic and Performance Evaluation of Hybrid RSA and ML-KEM Post Quantum Migration in a Simulated Enterprise Environment* (Version 1.0.0) [Computer software]. GitHub. https://github.com/Adam-tech674/pqc-migration-prioritisation

**Release:** v1.0.0 (30 December 2026).

A DOI has not yet been assigned. An archived DOI citation will be added when the authors approve depositing the release in an archival repository.

This citation refers to the software release, not to a formally published research paper. The paper citation will be added when publication details are confirmed.

## Contact

Adam Yakubu, adamyakubu4271@gmail.com
