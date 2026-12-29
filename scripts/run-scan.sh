#!/usr/bin/env bash
# ClaimReady Dual-Mode (Env / Interactive) RCM Scan Runner
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

echo "=== ClaimReady Pre-Flight Verification ==="
python3 --version
python3 -m claimready.cli doctor

MODE="${CLAIMREADY_MODE:-}"
if [[ -z "${MODE}" ]]; then
  read -r -p "Run mode [demo/scan] (default: demo): " MODE
  MODE="${MODE:-demo}"
fi

OUT_DIR="${CLAIMREADY_OUT_DIR:-reports}"
PRACTICE="${CLAIMREADY_PRACTICE:-}"

if [[ "${MODE}" == "demo" ]]; then
  PRACTICE="${PRACTICE:-Summit Multi-Specialty & Dental Group (Demo)}"
  echo "Running ClaimReady synthetic de-identified demo audit..."
  python3 -m claimready.cli demo --practice "${PRACTICE}" --out-dir "${OUT_DIR}"
elif [[ "${MODE}" == "scan" ]]; then
  INPUT_FILE="${CLAIMREADY_INPUT:-}"
  if [[ -z "${INPUT_FILE}" ]]; then
    read -r -p "Path to CSV/JSON/EDI 837/835 claims file: " INPUT_FILE
  fi
  if [[ -z "${PRACTICE}" ]]; then
    read -r -p "Practice name (default: Independent Clinic): " PRACTICE
    PRACTICE="${PRACTICE:-Independent Clinic}"
  fi
  EXCEPTIONS_ARG=()
  if [[ -n "${CLAIMREADY_EXCEPTIONS:-}" ]]; then
    EXCEPTIONS_ARG=(--exceptions "${CLAIMREADY_EXCEPTIONS}")
  fi
  echo "Running ClaimReady PHI-safe claim scrub on ${INPUT_FILE}..."
  python3 -m claimready.cli scan --input "${INPUT_FILE}" --practice "${PRACTICE}" --out-dir "${OUT_DIR}" "${EXCEPTIONS_ARG[@]}"
else
  echo "Unsupported mode: ${MODE}. Use 'demo' or 'scan'." >&2
  exit 1
fi

echo "Reports written to: ${REPO_ROOT}/${OUT_DIR}"
