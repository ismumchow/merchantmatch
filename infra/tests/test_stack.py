import sys
from pathlib import Path

from aws_cdk import App, Environment
from aws_cdk.assertions import Match, Template

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stacks.merchant_match_stack import MerchantMatchStack  # noqa: E402


def synth() -> Template:
    app = App()
    stack = MerchantMatchStack(
        app, "Test", env=Environment(account="123456789012", region="us-east-1")
    )
    return Template.from_stack(stack)


def test_aurora_serverless_v2_cluster():
    t = synth()
    t.resource_count_is("AWS::RDS::DBCluster", 1)
    t.has_resource_properties(
        "AWS::RDS::DBCluster",
        {
            "Engine": "aurora-postgresql",
            "DatabaseName": "merchantmatch",
            "StorageEncrypted": True,
            "ServerlessV2ScalingConfiguration": {"MinCapacity": 0.5, "MaxCapacity": 2},
        },
    )


def test_fargate_service_behind_alb_with_health_check():
    t = synth()
    t.resource_count_is("AWS::ECS::Service", 1)
    t.has_resource_properties(
        "AWS::ElasticLoadBalancingV2::TargetGroup", {"HealthCheckPath": "/api/v1/health/"}
    )
    # the web service plus the one-off migrate task
    t.resource_count_is("AWS::ECS::TaskDefinition", 2)
    t.has_resource_properties(
        "AWS::ECS::TaskDefinition",
        {"ContainerDefinitions": [Match.object_like({"Command": ["python", "manage.py", "migrate"]})]},
    )


def test_database_is_isolated_and_reachable_only_from_the_service():
    t = synth()
    t.resource_count_is("AWS::EC2::NatGateway", 1)
    ingress = t.find_resources("AWS::EC2::SecurityGroupIngress")
    db_rules = [r["Properties"] for r in ingress.values() if "Database" in str(r["Properties"].get("GroupId"))]
    assert len(db_rules) == 2  # the API service and the migrate task, nothing else
    assert all("SourceSecurityGroupId" in r for r in db_rules)
    assert all("CidrIp" not in r for r in db_rules)
    # the database lives in the isolated "data" subnets: no route to the NAT gateway
    t.has_resource_properties(
        "AWS::RDS::DBSubnetGroup",
        {
            "SubnetIds": [
                {"Ref": Match.string_like_regexp("Vpcdata.*")},
                {"Ref": Match.string_like_regexp("Vpcdata.*")},
            ]
        },
    )


def test_django_secret_key_is_its_own_secret_not_the_db_password():
    t = synth()
    # one generated secret for the database credentials, one for Django's SECRET_KEY
    t.resource_count_is("AWS::SecretsManager::Secret", 2)
    t.has_resource_properties(
        "AWS::SecretsManager::Secret",
        {"GenerateSecretString": {"PasswordLength": 64, "ExcludePunctuation": True}},
    )
    defs = t.find_resources("AWS::ECS::TaskDefinition")
    for d in defs.values():
        secrets = {s["Name"]: s["ValueFrom"] for s in d["Properties"]["ContainerDefinitions"][0]["Secrets"]}
        assert secrets["SECRET_KEY"] != secrets["DB_PASSWORD"]
