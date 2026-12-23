# Infrastructure (AWS CDK, Python)

One stack, `MerchantMatchStack`, describes the production shape of Merchant Match:

```
internet ──> ALB (public subnets) ──> Fargate service: Django + gunicorn (private subnets)
                                              │
                                              └──> Aurora PostgreSQL Serverless v2 (isolated subnets)
                                                   credentials in Secrets Manager
```

- **VPC**: 2 AZs, one NAT gateway (cost over redundancy for a portfolio stack).
- **Aurora PostgreSQL 16, Serverless v2**: 0.5 to 2 ACU, encrypted, 7-day backups, generated
  credentials. Only the API service's and the migrate task's security groups can reach port 5432.
- **ECS Fargate**: one 0.5 vCPU / 1 GB task built from `api/Dockerfile` (which also bundles the
  dashboard), health-checked on `/api/v1/health/`, circuit-breaker rollback on failed deploys.
  Django's `SECRET_KEY` is its own generated secret. `ALLOWED_HOSTS` is `*` because the ALB
  health-checks tasks by private IP; the service security group only admits the ALB.
- **Migrate task definition**: same image, `python manage.py migrate`, for one-off runs.

## Verified, not deployed

CI runs the assertions in `tests/` and `cdk synth` against a dummy account. Nothing here is
deployed; an Aurora cluster costs real money even idle.

## If you did deploy it

```bash
cd infra && python -m venv .venv && .venv/bin/pip install -r requirements.txt
npx aws-cdk@2 bootstrap            # once per account/region
npx aws-cdk@2 deploy               # builds and pushes the image, creates everything
# then run migrations and seed the catalog with the one-off task definition:
aws ecs run-task --cluster <ClusterName> --launch-type FARGATE \
  --task-definition <MigrateTaskDefinitionArn> \
  --network-configuration "awsvpcConfiguration={subnets=[<AppSubnetIds>],securityGroups=[<MigrateSecurityGroupId>]}"
aws ecs run-task ... --overrides '{"containerOverrides":[{"name":"migrate","command":["python","manage.py","seed_catalog"]}]}'
```

The angle-bracket values are stack outputs.
