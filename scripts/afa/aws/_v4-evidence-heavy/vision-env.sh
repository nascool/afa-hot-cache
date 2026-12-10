#!/bin/bash
# Non-secret shared config for all AFA vision scripts.
# Written by user-data at bootstrap. Sourced by every cron/service.
# NEVER contains: OAuth tokens, AWS access keys, refresh tokens, private keys.

# --- Config file location ---
# /etc/afa/vision.env

# --- Fields (populated by user-data-minicpm.sh at bootstrap) ---
# EVIDENCE_BUCKET=afa-evidence-YYYYMMDD-vision-proto
# AWS_REGION=us-east-1
# INSTANCE_ID=i-xxxxx
# INSTANCE_TYPE=r6i.2xlarge
# LLAMA_CPP_COMMIT=b3617
# LLAMA_CPP_SHA=<full-sha>
# HARD_STOP_POLICY=terminate|stop
# MAX_SESSION_HOURS=6
# MAX_DAILY_HOURS=8
# MAX_WEEKLY_HOURS=30
# MAX_WEEKLY_SPEND_USD=20
# COST_API_FAIL_CLOSED=true

# Usage in other scripts:
#   [ -f /etc/afa/vision.env ] && source /etc/afa/vision.env
