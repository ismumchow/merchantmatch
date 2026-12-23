"""Merchant Match on AWS: one ALB -> one Fargate service -> Aurora PostgreSQL Serverless v2.

Cost-conscious by design (one NAT gateway, 0.5-2 ACU, a single 0.5 vCPU task). The stack is
verified with `cdk synth` and the assertions in tests/; it is not deployed by CI.
"""

from pathlib import Path

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_ecs as ecs
from aws_cdk import aws_ecs_patterns as ecs_patterns
from aws_cdk import aws_logs as logs
from aws_cdk import aws_rds as rds
from aws_cdk import aws_secretsmanager as secretsmanager
from constructs import Construct

REPO_ROOT = Path(__file__).resolve().parents[2]
DB_NAME = "merchantmatch"
CONTAINER_PORT = 8000


class MerchantMatchStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        vpc = ec2.Vpc(
            self,
            "Vpc",
            max_azs=2,
            nat_gateways=1,
            subnet_configuration=[
                ec2.SubnetConfiguration(name="public", subnet_type=ec2.SubnetType.PUBLIC, cidr_mask=24),
                ec2.SubnetConfiguration(
                    name="app", subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS, cidr_mask=24
                ),
                ec2.SubnetConfiguration(
                    name="data", subnet_type=ec2.SubnetType.PRIVATE_ISOLATED, cidr_mask=24
                ),
            ],
        )

        db = rds.DatabaseCluster(
            self,
            "Database",
            engine=rds.DatabaseClusterEngine.aurora_postgres(
                version=rds.AuroraPostgresEngineVersion.VER_16_4
            ),
            writer=rds.ClusterInstance.serverless_v2("writer"),
            serverless_v2_min_capacity=0.5,
            serverless_v2_max_capacity=2,
            credentials=rds.Credentials.from_generated_secret("merchantmatch"),
            default_database_name=DB_NAME,
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_ISOLATED),
            storage_encrypted=True,
            backup=rds.BackupProps(retention=Duration.days(7)),
            removal_policy=RemovalPolicy.DESTROY,  # portfolio stack: nothing to keep
        )
        assert db.secret is not None

        cluster = ecs.Cluster(
            self, "Cluster", vpc=vpc, container_insights_v2=ecs.ContainerInsights.ENABLED
        )
        image = ecs.ContainerImage.from_asset(str(REPO_ROOT), file="api/Dockerfile")
        log_group = logs.LogGroup(
            self, "ApiLogs", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY
        )
        django_secret = secretsmanager.Secret(
            self,
            "DjangoSecretKey",
            description="Django SECRET_KEY for Merchant Match",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                password_length=64, exclude_punctuation=True
            ),
        )
        # ALLOWED_HOSTS stays "*": the ALB health-checks tasks by private IP (Host header is
        # the IP), and Django cannot wildcard IP ranges. The service security group only
        # admits the load balancer, so the host header is not a trust boundary here.
        environment = {"DEBUG": "false", "ALLOWED_HOSTS": "*", "DB_NAME": DB_NAME}
        secrets = {
            "DB_HOST": ecs.Secret.from_secrets_manager(db.secret, "host"),
            "DB_PORT": ecs.Secret.from_secrets_manager(db.secret, "port"),
            "DB_USER": ecs.Secret.from_secrets_manager(db.secret, "username"),
            "DB_PASSWORD": ecs.Secret.from_secrets_manager(db.secret, "password"),
            "SECRET_KEY": ecs.Secret.from_secrets_manager(django_secret),
        }

        service = ecs_patterns.ApplicationLoadBalancedFargateService(
            self,
            "Api",
            cluster=cluster,
            cpu=512,
            memory_limit_mib=1024,
            desired_count=1,
            min_healthy_percent=100,
            max_healthy_percent=200,
            circuit_breaker=ecs.DeploymentCircuitBreaker(enable=True, rollback=True),
            public_load_balancer=True,
            task_image_options=ecs_patterns.ApplicationLoadBalancedTaskImageOptions(
                image=image,
                container_port=CONTAINER_PORT,
                environment=environment,
                secrets=secrets,
                log_driver=ecs.LogDrivers.aws_logs(stream_prefix="api", log_group=log_group),
            ),
            task_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS),
        )
        service.target_group.configure_health_check(
            path="/api/v1/health/", healthy_threshold_count=2, interval=Duration.seconds(30)
        )
        db.connections.allow_default_port_from(service.service, "API tasks")

        # One-off task for migrations and seeding: `aws ecs run-task` with this definition.
        migrate = ecs.FargateTaskDefinition(self, "MigrateTask", cpu=512, memory_limit_mib=1024)
        migrate.add_container(
            "migrate",
            image=image,
            command=["python", "manage.py", "migrate"],
            environment=environment,
            secrets=secrets,
            logging=ecs.LogDrivers.aws_logs(stream_prefix="migrate", log_group=log_group),
        )
        migrate_sg = ec2.SecurityGroup(
            self, "MigrateSecurityGroup", vpc=vpc, description="One-off migrate/seed tasks"
        )
        db.connections.allow_default_port_from(migrate_sg, "migrate task")

        CfnOutput(self, "ApiUrl", value=f"http://{service.load_balancer.load_balancer_dns_name}")
        CfnOutput(self, "DatabaseSecretArn", value=db.secret.secret_arn)
        CfnOutput(self, "MigrateTaskDefinitionArn", value=migrate.task_definition_arn)
        CfnOutput(self, "ClusterName", value=cluster.cluster_name)
        CfnOutput(self, "MigrateSecurityGroupId", value=migrate_sg.security_group_id)
        CfnOutput(
            self,
            "AppSubnetIds",
            value=",".join(
                vpc.select_subnets(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS).subnet_ids
            ),
        )
