#!/usr/bin/env python3
import os

from aws_cdk import App, Environment

from stacks.merchant_match_stack import MerchantMatchStack

app = App()
MerchantMatchStack(
    app,
    "MerchantMatchStack",
    env=Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=os.environ.get("CDK_DEFAULT_REGION", "us-east-1"),
    ),
    description="Merchant Match: Django enrichment API on Fargate with Aurora PostgreSQL Serverless v2",
)
app.synth()
