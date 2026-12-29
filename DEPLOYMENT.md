# ClaimReady Deployment Guide

## 1. Local Workstation / Private Server Deployment

### 1.1 Install Python Package & Verify

```powershell
python -m pip install --upgrade pip
pip install -e ".[dev]"
claimready catalog verify
claimready doctor
python -m pytest
```

### 1.2 Run Local Portal Preview

```powershell
cd amplify-app
npm install
npm run build
npm run dev
```

Open `http://localhost:5173` and use **Load Assessment JSON** to inspect any local de-identified ClaimReady JSON report directly in the browser.

## 2. AWS HIPAA-Aligned Authenticated Portal Deployment

The CloudFormation stack (`infrastructure/cloudformation/platform-stack.yaml`) provisions:
- KMS Customer Managed Key (CMK) with automatic rotation
- Private S3 portal bucket with KMS encryption, public access block, versioning, and TLS-only bucket policy
- CloudFront distribution with Origin Access Control (OAC)
- Amazon Cognito User Pool (`RCMAdmins` and `RCMViewers` groups) with OAuth 2.0 Authorization Code + PKCE public client (no client secret)
- API Gateway HTTP API protected by a Cognito JWT Authorizer
- Configurable Amazon CloudWatch Logs group encrypted with KMS (default `/claimready/platform`)
- DynamoDB RCM trends table with KMS encryption and Point-in-Time Recovery (PITR)
- EventBridge scheduled trigger for daily trend aggregation

### 2.1 Pre-Flight AWS Verification

```bash
aws sts get-caller-identity --output table
```

### 2.2 Automated Deployment Script (Dual Env / Interactive)

```bash
export CLAIMREADY_STACK_NAME="claimready-platform"
export CLAIMREADY_ADMIN_EMAIL="rcm.admin@clinic.org"
export CLAIMREADY_LOG_GROUP="/claimready/platform"
export AWS_REGION="us-east-1"

bash scripts/deploy-authenticated-app.sh
```

Or run `bash scripts/deploy-authenticated-app.sh` without environment variables to follow interactive prompts.

### 2.3 Cognito Post-Deployment Configuration

1. Check the `AdminEmail` inbox for the temporary Cognito password.
2. Navigate to the Portal URL (`CustomPortalUrl` or `CloudFrontUrl`) output by the deployment script.
3. Click **Sign In with Cognito**, set a permanent 12+ character password, and configure TOTP MFA if required by clinic policy.

## 3. Custom Domain Setup (`claim.velatrix.io`)

ClaimReady supports hosting the authenticated CloudFront portal on `claim.velatrix.io` using a single `*.velatrix.io` ACM certificate issued in `us-east-1`. This design is compatible with HIPAA AWS account isolation: request or validate the `*.velatrix.io` ACM certificate in `us-east-1` inside the dedicated HIPAA AWS account via DNS validation CNAMEs in Cloudflare or Route 53 so no cross-account certificate sharing or PHI egress occurs.

### 3.1 Option A: Cloudflare DNS CNAME (Recommended when DNS is on Cloudflare)

1. Request a `*.velatrix.io` ACM certificate in `us-east-1` in the target HIPAA AWS account and complete DNS validation in Cloudflare.
2. Deploy with `ROUTE53_HOSTED_ZONE_ID` left empty:

```bash
export CLAIMREADY_STACK_NAME="claimready-platform"
export CLAIMREADY_ADMIN_EMAIL="rcm.admin@clinic.org"
export CUSTOM_DOMAIN_NAME="claim.velatrix.io"
export ACM_CERTIFICATE_ARN="arn:aws:acm:us-east-1:<account-id>:certificate/<cert-id>"
export ROUTE53_HOSTED_ZONE_ID=""

bash scripts/deploy-authenticated-app.sh
```

3. Use the `CloudFrontCnameTarget` printed by the script to add a DNS record in Cloudflare:
   - Type: `CNAME`
   - Name: `claim`
   - Target: `<CloudFrontCnameTarget>` (for example, `d111111abcdef8.cloudfront.net`)
   - Proxy status: DNS only (grey cloud) recommended to preserve end-to-end CloudFront TLS.

### 3.2 Option B: Route 53 Alias Record

If `velatrix.io` is hosted in Amazon Route 53, supply the Hosted Zone ID so CloudFormation creates the `A` Alias record (`PortalDnsRecord`) automatically:

```bash
export CUSTOM_DOMAIN_NAME="claim.velatrix.io"
export ACM_CERTIFICATE_ARN="arn:aws:acm:us-east-1:<account-id>:certificate/<cert-id>"
export ROUTE53_HOSTED_ZONE_ID="Z0123456789ABCDEFGHIJ"

bash scripts/deploy-authenticated-app.sh
```

## 4. Teardown

```bash
bash scripts/teardown.sh
```
