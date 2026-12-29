#!/bin/bash
# Samples the average CPU clock speed and package temperature once a second.
# Run it on the laptop (not in a container) in a second terminal while a test runs.
# Usage: ./freq_monitor.sh results/raw/freq_<tag>.csv      (stop with Ctrl+C)
out="${1:-freq.csv}"
mkdir -p "$(dirname "$out")"
echo "epoch,avg_mhz,max_mhz,package_temp_c,no_turbo" > "$out"
while true; do
  mhz=$(awk '/cpu MHz/ {s+=$4; n++; if ($4>m) m=$4} END {printf "%.0f,%.0f", s/n, m}' /proc/cpuinfo)
  temp=""
  for z in /sys/class/thermal/thermal_zone*; do
    if [ "$(cat $z/type 2>/dev/null)" = "x86_pkg_temp" ]; then temp=$(( $(cat $z/temp) / 1000 )); fi
  done
  nt=$(cat /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null)
  echo "$(date +%s),$mhz,$temp,$nt" >> "$out"
  sleep 1
done
