#!/bin/bash
# CloudWatch: minimal dashboard, only what matters.
# Run once from local machine.

set -euo pipefail

DASHBOARD_NAME="afa-vision-proto"
REGION="${AWS_DEFAULT_REGION:-us-east-1}"

cat > /tmp/dashboard.json <<EOF
{
  "widgets": [
    {
      "type": "metric",
      "properties": {
        "metrics": [["AWS/EC2", "CPUUtilization", {"stat": "Average"}]],
        "period": 300,
        "region": "$REGION",
        "title": "CPU %"
      }
    },
    {
      "type": "metric",
      "properties": {
        "metrics": [
          ["AWS/EC2", "NetworkIn", {"stat": "Sum"}],
          ["AWS/EC2", "NetworkOut", {"stat": "Sum"}]
        ],
        "period": 300,
        "region": "$REGION",
        "title": "Network"
      }
    },
    {
      "type": "metric",
      "properties": {
        "metrics": [["AFA/Vision", "VisionInferenceCount", {"stat": "Sum"}]],
        "period": 300,
        "region": "$REGION",
        "title": "Inference count"
      }
    },
    {
      "type": "metric",
      "properties": {
        "metrics": [["AFA/Vision", "VisionLatencyMs", {"stat": "p50"}]],
        "period": 300,
        "region": "$REGION",
        "title": "Latency p50 (ms)"
      }
    }
  ]
}
EOF

aws cloudwatch put-dashboard --dashboard-name "$DASHBOARD_NAME" \
    --dashboard-body file:///tmp/dashboard.json

echo "[cloudwatch] Dashboard '$DASHBOARD_NAME' created in $REGION"
echo "[cloudwatch] URL: https://${REGION}.console.aws.amazon.com/cloudwatch/home?region=${REGION}#dashboards:name=${DASHBOARD_NAME}"
