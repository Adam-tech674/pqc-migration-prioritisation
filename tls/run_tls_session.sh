#!/bin/bash
# One TLS measurement session: records the conditions, then runs tls_bench three times.
# Usage (from the project folder):  ./tls/run_tls_session.sh s1
# s1, s2, s3 are the session labels. Results go to results/raw/ and are never overwritten.
P="${OPENSSL_PREFIX:-$HOME/openssl35}"
TAG="$1"
if [ -z "$TAG" ]; then echo "usage: $0 SESSION_LABEL (for example s1)"; exit 2; fi
mkdir -p results/raw
META="results/raw/meta_tls_${TAG}.txt"
if [ -e "$META" ]; then echo "$META already exists. Use a new label."; exit 1; fi
{
  echo "session: $TAG"
  echo "date utc:   $(date -u '+%Y-%m-%d %H:%M:%S')"
  echo "date local: $(date '+%Y-%m-%d %H:%M:%S %Z')"
  echo "kernel: $(uname -r)"
  echo "openssl: $("$P/bin/openssl" version)"
  echo "cpu: $(lscpu | grep 'Model name' | sed 's/  */ /g')"
  echo "intel_pstate: $(cat /sys/devices/system/cpu/intel_pstate/status 2>/dev/null)"
  echo "no_turbo: $(cat /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null)"
  echo "governor: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)"
  echo "ac_online: $(cat /sys/class/power_supply/A*/online 2>/dev/null | tr '\n' ' ')"
  echo "uptime: $(uptime)"
  echo "load before: $(cut -d' ' -f1-3 /proc/loadavg)"
} > "$META"
for i in 1 2 3; do
  echo "--- run $i of 3 ($TAG) ---"
  ./tls/tls_bench tls/cert.pem tls/key.pem 1000 100 "results/raw/tls_${TAG}_run${i}.csv" X25519 X25519MLKEM768 MLKEM768 || exit 1
done
echo "load after: $(cut -d' ' -f1-3 /proc/loadavg)" >> "$META"
echo "Done. Files: results/raw/tls_${TAG}_run1..3.csv, their .sizes.csv files and $META"
