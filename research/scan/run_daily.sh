#!/bin/bash
# Runs the 002 paper-trading job (EXECUTION.md P1). Scheduled by research/scan/com.indicator.daily-scan.plist.
cd "$(dirname "$0")/../.." || exit 1
[ "$(date +%u)" -ge 6 ] && exit 0   # weekends: no session
research/.venv/bin/python research/scan/daily_job.py >> research/scan/out/daily_job.log 2>&1
