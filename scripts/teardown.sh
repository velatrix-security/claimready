#!/usr/bin/env bash
# ClaimReady Cleanup & Teardown Script (Local Artifacts + Optional AWS Stack)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

CLEAN_LOCAL="${CLAIMREADY_CLEAN_LOCAL:-}"
if [[ -z "${CLEAN_LOCAL}" ]]; then
  read -r -p "Remove local generated reports/ and backups/? [y/N]: " CLEAN_LOCAL
fi

if [[ "${CLEAN_LOCAL}" =~ ^[Yy]$ ]]; then
  rm -rf "${REPO_ROOT}/reports" "${REPO_ROOT}/backups"
  echo "Removed local reports/ and backups/."
fi

STACK_NAME="${CLAIMREADY_STACK_NAME:-}"
AWS_REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-us-east-1}}"
if [[ -z "${STACK_NAME}" ]]; then
  read -r -p "AWS CloudFormation stack name to delete (leave blank to skip AWS teardown): " STACK_NAME
fi

if [[ -n "${STACK_NAME}" ]]; then
  echo "Checking S3 portal bucket for stack ${STACK_NAME}..."
  PORTAL_BUCKET=$(aws cloudformation describe-stacks --region "${AWS_REGION}" --stack-name "${STACK_NAME}" --query "Stacks[0].Outputs[?OutputKey=='PortalBucketName'].OutputValue" --output text 2>/dev/null || true)
  if [[ -n "${PORTAL_BUCKET}" && "${PORTAL_BUCKET}" != "None" ]]; then
    echo "Emptying S3 bucket s3://${PORTAL_BUCKET}..."
    aws s3 rm "s3://${PORTAL_BUCKET}" --recursive --region "${AWS_REGION}" || true
  fi
  echo "Deleting CloudFormation stack ${STACK_NAME}..."
  aws cloudformation delete-stack --region "${AWS_REGION}" --stack-name "${STACK_NAME}"
  aws cloudformation wait stack-delete-complete --region "${AWS_REGION}" --stack-name "${STACK_NAME}"
  echo "AWS stack ${STACK_NAME} deleted."
fi
