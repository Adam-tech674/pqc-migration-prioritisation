# Lab notebook

Project: Risk based prioritisation heuristic for hybrid RSA-Kyber (ML-KEM) migration
Author: Adam Yakubu

## How to read this notebook

This notebook was reconstructed on 16 October 2026 and extended on 18 October 2026 with the supplementary runs. It was built from file timestamps in results/raw, the run metadata files (meta_*.json), the migration log, the system update log (apt history.log) and the author's own statements. It is not a record written at the time of each run. Each entry shows its source so that nothing is presented as more certain than it is. All times are local time (UTC+1) unless marked UTC.

## Environment

- Laptop with an Intel Core i7 10510U, 8 logical CPUs, 16 GB RAM
- Ubuntu 24.04.5 LTS
- Python 3.12.3 (host virtual environment), containers built from python:3.12-slim
- Laptop was plugged in to mains power during the confirmatory runs (author's recollection). Power mode not recorded.

## System update during the study

On 14 October 2026 at 14:57 an update ran (source: apt history.log). It happened after Confirmation A and before Confirmation B. Packages that matter for the experiments:

- Linux kernel 7.0.0-34 to 7.0.0-38
- Docker CE 29.8.1 to 29.9.0 and docker-ce-cli to 29.9.0
- containerd.io 2.3.5 to 2.4.2
- Docker Compose plugin 5.5.1 to 5.6.0
- Docker buildx plugin 0.37.1 to 0.38.0
- OpenSSL 3.0.13-0ubuntu3.15 to 3.0.13-0ubuntu3.16 (system library)
- thermald 2.5.6-2ubuntu0.24.04.5 to 2.5.6-2ubuntu0.24.04.6 (thermal management)

Docker CE 29.8.1 and Compose 5.5.1 were first installed on 17 September 2026 at 14:01 (apt history, compressed logs searched). No Docker upgrade is recorded between that date and 14 October, so every run before the update used these versions.

The automatic update on 15 October at 10:57 (three entries, unattended-upgrade) only removed the old kernel 7.0.0-31 with its headers and tools. It installed and upgraded nothing.

Runs before this update: pilots, sequencer run and Confirmation A. Runs after it: Confirmation B, Confirmation C and the breakdown run.

## Run log

| Label | Tag | Date and time | What was run | Source | Notes |
|---|---|---|---|---|---|
| Sequencer run | migration_log.csv | 23 Sep, 10:27 UTC | One pass, eight assets, ranked order, baseline weights | Timestamps inside migration_log.csv | Handshake times 2.043 to 2.411 ms |
| P1 | session1 | 1 Oct, 13:46 to 13:56 | Latency, then throughput (sequential) | File timestamps | No in process file, no metadata file. Original client. |
| P2 | session2 | 3 Oct, 11:10 to 11:11 | Latency, then throughput (sequential) | File timestamps | No in process file, no metadata file |
| P3 | session3 | 3 Oct, 11:14 to 11:16 | Latency, then throughput (sequential) | File timestamps | No in process file, no metadata file |
| P4 | strongnet1 | 3 Oct, 13:10 to 13:11 | In process, latency, throughput (sequential) | File timestamps and meta file | Condition test: different network setup (author) |
| P5 | session4 | 3 Oct, 13:22 (throughput 13 Oct, 09:44 to 09:45) | In process and latency; throughput on a later day | File timestamps and meta file | Throughput file is from 13 October |
| P6 | session5 | 3 Oct, 13:48 (throughput 14 Oct, 10:57 to 10:58) | In process; throughput on a later day | File timestamps and meta file | No latency file. Repeated because background applications were contaminating timings (author). |
| P7 | session6 | 3 Oct, 13:48 | In process | File timestamps and meta file | No latency or throughput file. Repeated for the same reason as P6 (author). |
| P8 | freshboot1 | 3 Oct, 14:22 to 14:23 | Latency, then throughput (sequential) | File timestamps | Condition test: freshly rebooted host (author). No in process file. |
| Confirmation A | day2 | 14 Oct, 13:39 to 13:48 | Latency, throughput (alternating), in process | File timestamps and meta file | Kernel 7.0.0-34. File times show the in process run after the network runs. The author states this is a timestamp error and that the order matched Confirmation B. |
| Confirmation B | day3 | 15 Oct, 11:19 to 11:23 | In process (server stopped), then throughput, then latency | File timestamps and meta file | Kernel 7.0.0-38 |
| Confirmation C | day4 | 16 Oct, 11:58 to 12:02 | In process (server stopped), then throughput, then latency | Terminal output and meta file | Kernel 7.0.0-38. Latency 8.1% overhead, in process 10.3% |
| Breakdown run | breakdown1 | 16 Oct, 12:17 | Component breakdown (server stopped) | Terminal output and meta file | Kernel 7.0.0-38. RSA 2.162 ms, hybrid 2.384 ms |

## Supplementary runs (18 October 2026)

These runs were added after the confirmatory runs. Sections 3.7.5 and 3.7.6 of the thesis describe them. Times are local time (WAT, UTC+1). Sources are the clock file timestamps, the meta_tls files and the author's statements.

| Label | Tag | Date and time | What was run | Source | Notes |
|---|---|---|---|---|---|
| Ceiling run 1 | ceiling1 | 18 Oct, about 04:41 to 04:53 (clock files) | Original server (hybrid and RSA only), null server (first attempts), two and four process servers | Clock file timestamps, terminal output | First null server attempts had errors at 20 clients and are superseded. Date of the throughput files themselves not separately recorded. |
| Clock record A1 | freq_ceiling1_A1 | 18 Oct, 04:41 | Processor clock, package temperature, turbo setting, once a second | Epoch values inside the file | Average clock in loaded seconds about 2.4 GHz, temperature up to 91 C |
| Clock record A2 | freq_ceiling1_A2 | 18 Oct, 04:46 | Same | Epoch values inside the file | About 2.3 GHz, up to 94 C |
| Clock record A3 | freq_ceiling1_A3 | 18 Oct, 04:52 | Same | Epoch values inside the file | About 2.2 GHz, up to 92 C |
| Ceiling run 2 | ceiling2 | Not recorded | Original server, RSA only, repeat | File content | Time not recorded |
| Ceiling run 3 | ceiling3 | Not recorded | Null server rerun after the accept loop fault was corrected, and four process alternating test (mp4_alt) | File content and the author's statements | Zero errors. mp4_alt added after seeing the earlier results, so it is exploratory. |
| TLS s1 | tls_s1_run1 to run3 | 18 Oct, 10:58 to about 11:05 | tls_bench, three runs of 1,000 trials | meta_tls_s1.txt | Plugged in, powersave, turbo allowed. Load average at start 1.06 (busy), after 1.04. No clock record. |
| TLS s2 | tls_s2_run1 to run3 | 18 Oct, 12:00 | Same | meta_tls_s2.txt | Load average at start 0.08. No clock record. |
| TLS s3 | tls_s3_run1 to run3 | 18 Oct, 13:04 | Same | meta_tls_s3.txt | Load average at start 0.26. No clock record. |

Reasons for repeats in this set: the first null server attempts failed because of a fault in the program (accept loop), which was corrected. No TLS session was repeated. A proposed extra session (s4 with a clock record) was not run.

Software for the TLS runs: OpenSSL 3.5.9 built from source in a private folder. The system OpenSSL (3.0.13) was not changed.

## Rules followed

- Keypairs were generated once, outside the timed region.
- RSA and hybrid were alternated within a run.
- Each confirmatory run was carried out once and its result kept.
- No numerical threshold for consistency across runs was set before the runs.

## Open items

- Say where the first attempts of the repeated pilot runs (P6, P7 and the throughput files of P5 and P6) are stored. The author states they still exist.
- Power mode during the confirmatory runs was not recorded.
- Exact times of ceiling2, ceiling3 and the throughput files of ceiling1 were not recorded. Add them from the file timestamps (ls -l --time-style=full-iso results/raw).
- The cause of the busy machine at the start of TLS s1 was not found. No process list was saved.
- No clock or temperature record exists for the TLS sessions or the confirmatory runs.
- Confirm the library versions inside the containers match the host virtual environment (see the command below).

```
docker compose -f docker/docker-compose.yml run --rm client pip list | grep -i -E "pycryptodome|oqs"
docker run --rm python:3.12-slim python --version
```

## Template for new entries

| Label | Tag | Date and time | Command | Plugged in? Power mode? | Anything unusual |
|---|---|---|---|---|---|
|  |  |  |  |  |  |
