#!/usr/bin/env bash
# ClaimReady HIPAA-Aligned Authenticated Portal Deployment Script (Dual Env / Interactive)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

echo "=== ClaimReady AWS Pre-Flight Verification ==="
aws sts get-caller-identity --output table

STACK_NAME="${CLAIMREADY_STACK_NAME:-}"
if [[ -z "${STACK_NAME}" ]]; then
  read -r -p "CloudFormation stack name (default: claimready-platform): " STACK_NAME
  STACK_NAME="${STACK_NAME:-claimready-platform}"
fi

AWS_REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-us-east-1}}"
ADMIN_EMAIL="${CLAIMREADY_ADMIN_EMAIL:-}"
if [[ -z "${ADMIN_EMAIL}" ]]; then
  read -r -p "Initial RCMAdmins user email: " ADMIN_EMAIL
fi

LOG_GROUP_NAME="${CLAIMREADY_LOG_GROUP:-/claimready/platform}"
if [[ -z "${CLAIMREADY_LOG_GROUP:-}" ]]; then
  read -r -p "CloudWatch Log Group name (default: /claimready/platform): " INPUT_LOG_GROUP
  LOG_GROUP_NAME="${INPUT_LOG_GROUP:-/claimready/platform}"
fi

CUSTOM_DOMAIN_NAME="${CUSTOM_DOMAIN_NAME:-claim.velatrix.io}"
ACM_CERTIFICATE_ARN="${ACM_CERTIFICATE_ARN:-}"
ROUTE53_HOSTED_ZONE_ID="${ROUTE53_HOSTED_ZONE_ID:-}"

echo "Deploying CloudFormation stack ${STACK_NAME} in ${AWS_REGION}..."
aws cloudformation deploy \
  --region "${AWS_REGION}" \
  --stack-name "${STACK_NAME}" \
  --template-file "${REPO_ROOT}/infrastructure/cloudformation/platform-stack.yaml" \
  --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides \
    AdminEmail="${ADMIN_EMAIL}" \
    CloudWatchLogGroupName="${LOG_GROUP_NAME}" \
    CustomDomainName="${CUSTOM_DOMAIN_NAME}" \
    AcmCertificateArn="${ACM_CERTIFICATE_ARN}" \
    Route53HostedZoneId="${ROUTE53_HOSTED_ZONE_ID}"

PORTAL_BUCKET=$(aws cloudformation describe-stacks --region "${AWS_REGION}" --stack-name "${STACK_NAME}" --query "Stacks[0].Outputs[?OutputKey=='PortalBucketName'].OutputValue" --output text)
CLOUDFRONT_URL=$(aws cloudformation describe-stacks --region "${AWS_REGION}" --stack-name "${STACK_NAME}" --query "Stacks[0].Outputs[?OutputKey=='CloudFrontUrl'].OutputValue" --output text)
CUSTOM_PORTAL_URL=$(aws cloudformation describe-stacks --region "${AWS_REGION}" --stack-name "${STACK_NAME}" --query "Stacks[0].Outputs[?OutputKey=='CustomPortalUrl'].OutputValue" --output text)
CLOUDFRONT_CNAME_TARGET=$(aws cloudformation describe-stacks --region "${AWS_REGION}" --stack-name "${STACK_NAME}" --query "Stacks[0].Outputs[?OutputKey=='CloudFrontCnameTarget'].OutputValue" --output text)
COGNITO_DOMAIN=$(aws cloudformation describe-stacks --region "${AWS_REGION}" --stack-name "${STACK_NAME}" --query "Stacks[0].Outputs[?OutputKey=='CognitoDomainUrl'].OutputValue" --output text)
COGNITO_CLIENT_ID=$(aws cloudformation describe-stacks --region "${AWS_REGION}" --stack-name "${STACK_NAME}" --query "Stacks[0].Outputs[?OutputKey=='CognitoClientId'].OutputValue" --output text)
API_URL=$(aws cloudformation describe-stacks --region "${AWS_REGION}" --stack-name "${STACK_NAME}" --query "Stacks[0].Outputs[?OutputKey=='ApiEndpointUrl'].OutputValue" --output text)

PORTAL_URL="${CUSTOM_PORTAL_URL:-${CLOUDFRONT_URL}}"

echo "Building Amplify React portal with Cognito PKCE configuration..."
cd "${REPO_ROOT}/amplify-app"
npm ci || npm install
VITE_COGNITO_DOMAIN="${COGNITO_DOMAIN}" \
VITE_COGNITO_CLIENT_ID="${COGNITO_CLIENT_ID}" \
VITE_COGNITO_REDIRECT_URI="${PORTAL_URL}/" \
VITE_API_ENDPOINT="${API_URL}" \
npm run build

echo "Syncing static bundle to private S3 bucket s3://${PORTAL_BUCKET}..."
aws s3 sync dist/ "s3://${PORTAL_BUCKET}/" --delete --region "${AWS_REGION}"

echo "Deployment complete."
echo "Portal URL: ${PORTAL_URL}"
echo "CloudFront URL: ${CLOUDFRONT_URL}"
echo "Cognito Domain: ${COGNITO_DOMAIN}"
echo "CloudWatch Log Group: ${LOG_GROUP_NAME}"
if [[ -z "${ROUTE53_HOSTED_ZONE_ID}" ]]; then
  SUBDOMAIN_LABEL="${CUSTOM_DOMAIN_NAME%%.*}"
  echo "Cloudflare DNS CNAME: ${SUBDOMAIN_LABEL} -> ${CLOUDFRONT_CNAME_TARGET} (CNAME ${CUSTOM_DOMAIN_NAME} -> ${CLOUDFRONT_CNAME_TARGET})"
fi
