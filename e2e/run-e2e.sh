#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

USE_DOCKER=false
DRY_RUN=false
TARGET_URL=""
EXTRA_ARGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --docker)
      USE_DOCKER=true
      shift
      ;;
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    --url)
      if [[ $# -lt 2 ]]; then
        echo "Error: --url requires a value (e.g. --url https://agriconnect2.akvotest.org)" >&2
        exit 1
      fi
      TARGET_URL="$2"
      shift 2
      ;;
    -h|--help)
      cat <<'EOF'
AgriConnect Playwright E2E Runner

Usage:
  ./run-e2e.sh [OPTIONS] [-- PLAYWRIGHT_ARGS...]

Options:
  --docker          Run inside Docker (mcr.microsoft.com/playwright)
  --url <URL>       Override AGRICONNECT_BASE_URL from .env.e2e
  --dry-run         Validate config & list tests without hitting the target site
  -h, --help        Show this help message

Examples:
  ./run-e2e.sh --dry-run --url https://agriconnect2.akvotest.org
  ./run-e2e.sh --docker --dry-run
  ./run-e2e.sh --docker
  ./run-e2e.sh --docker --url https://agriconnect2.akvotest.org
  ./run-e2e.sh --url http://localhost:3000 -- --headed
EOF
      exit 0
      ;;
    --)
      shift
      EXTRA_ARGS+=("$@")
      break
      ;;
    *)
      EXTRA_ARGS+=("$1")
      shift
      ;;
  esac
done

if [[ -n "${TARGET_URL}" ]]; then
  export AGRICONNECT_BASE_URL="${TARGET_URL}"
fi

ENV_FILE_STATUS="not found (using exported env / defaults)"
if [[ -f ".env.e2e" ]]; then
  ENV_FILE_STATUS="found (.env.e2e)"
fi

if [[ "${DRY_RUN}" == "true" ]]; then
  echo "=== AgriConnect E2E Dry-Run ==="
  echo "Mode           : $( [[ "${USE_DOCKER}" == "true" ]] && echo "Docker" || echo "Local" )"
  echo "Env file       : ${ENV_FILE_STATUS}"
  echo "Target URL     : ${AGRICONNECT_BASE_URL:-"(from .env.e2e or default https://agriconnect2.akvotest.org)"}"
  echo "Playwright args: ${EXTRA_ARGS[*]:-"<none>"}"

  if [[ "${USE_DOCKER}" == "true" ]]; then
    COMPOSE_ARGS=(-f docker-compose.e2e.yml)
    if [[ -f ".env.e2e" ]]; then
      COMPOSE_ARGS+=(--env-file .env.e2e)
    fi
    echo "Command        : docker compose ${COMPOSE_ARGS[*]} run --rm agriconnect-e2e npx playwright test --list ${EXTRA_ARGS[*]:-}"
    docker compose "${COMPOSE_ARGS[@]}" config --quiet
    echo "Compose config : valid"
    if [[ -d "node_modules/@playwright/test" ]]; then
      npx playwright test --list ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}
    else
      echo "Test list      : skipped locally (run 'npm install' or '--docker' without '--dry-run' to build image)"
    fi
  else
    echo "Command        : npx playwright test ${EXTRA_ARGS[*]:-}"
    if [[ -d "node_modules/@playwright/test" ]]; then
      npx playwright test --list ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}
    else
      echo "Test list      : skipped (run 'npm install' first to enable 'playwright test --list')"
    fi
  fi
  exit 0
fi

if [[ "${USE_DOCKER}" == "true" ]]; then
  COMPOSE_ARGS=(-f docker-compose.e2e.yml)
  if [[ -f ".env.e2e" ]]; then
    COMPOSE_ARGS+=(--env-file .env.e2e)
  fi
  echo "Running Playwright E2E in Docker (AGRICONNECT_BASE_URL=${AGRICONNECT_BASE_URL:-from .env.e2e/default})..."
  docker compose "${COMPOSE_ARGS[@]}" build
  TEST_EXIT=0
  docker compose "${COMPOSE_ARGS[@]}" run --rm agriconnect-e2e bash -c \
    "npx playwright test ${EXTRA_ARGS[*]:-} || EXIT_CODE=\$?; node scripts/generate-pdf-report.js; exit \${EXIT_CODE:-0}" || TEST_EXIT=$?
  echo "PDF report saved to: e2e/reports/agriconnect-e2e-report.pdf"
  exit "${TEST_EXIT}"
else
  echo "Running Playwright E2E locally (AGRICONNECT_BASE_URL=${AGRICONNECT_BASE_URL:-from .env.e2e/default})..."
  TEST_EXIT=0
  npx playwright test ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"} || TEST_EXIT=$?
  node scripts/generate-pdf-report.js
  echo "PDF report saved to: e2e/reports/agriconnect-e2e-report.pdf"
  exit "${TEST_EXIT}"
fi
