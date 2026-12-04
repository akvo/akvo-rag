#!/usr/bin/env bash
set -euo pipefail

REF="${1:-main}"

if ! command -v gh >/dev/null 2>&1; then
  echo "Error: GitHub CLI (gh) is not installed. Install it from https://cli.github.com/" >&2
  exit 1
fi

if ! gh auth status >/dev/null 2>&1; then
  echo "Error: GitHub CLI is not authenticated. Run: gh auth login -h github.com" >&2
  exit 1
fi

echo "Triggering Deploy AgriConnect to Test Cluster (ref: ${REF})..."
gh workflow run deploy-agriconnect.yml --ref "${REF}"

echo "Workflow dispatched. Check status with:"
echo "  gh run list --workflow=deploy-agriconnect.yml --limit 1"
