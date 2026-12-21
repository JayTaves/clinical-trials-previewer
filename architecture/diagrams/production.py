"""Production AWS architecture for the Clinical Trial Explorer.

Renders architecture/production.png. Needs Graphviz (`dot`) on PATH:

    uv run --group diagrams python architecture/diagrams/production.py
"""

from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.aws.compute import Lambda
from diagrams.aws.cost import Budgets
from diagrams.aws.devtools import Codebuild, Codepipeline
from diagrams.aws.general import User
from diagrams.aws.integration import EventbridgeScheduler, SNS, SQS, StepFunctions
from diagrams.aws.management import Cloudtrail, Cloudwatch
from diagrams.aws.ml import Bedrock
from diagrams.aws.network import CloudFront, Route53
from diagrams.aws.security import WAF
from diagrams.aws.storage import S3
from diagrams.onprem.network import Internet
from diagrams.onprem.vcs import Github

OUT = Path(__file__).resolve().parents[1] / "production"

GRAPH = {"fontsize": "22", "pad": "0.4", "nodesep": "0.7", "ranksep": "1.1", "labelloc": "t"}
NODE = {"fontsize": "12"}
EDGE = {"fontsize": "11"}

# Edge colours by flow, so the main paths can be followed by eye.
INGEST, ENRICH, PUBLISH, SERVE, OPS, REVIEW = "#1f77b4", "#9467bd", "#2ca02c", "#ff7f0e", "#7f7f7f", "#d62728"


def build(show: bool = False) -> None:
    # Data flows left to right; Step Functions gets one edge ("runs steps 1-5") instead of one per step, and each
    # stage's label carries its step number, so the orchestration reads without arrows crossing the picture.
    with Diagram(
        "Clinical Trial Explorer: production on AWS",
        filename=str(OUT),
        outformat="png",
        show=show,
        direction="LR",
        graph_attr=GRAPH | {"splines": "spline", "newrank": "true"},
        node_attr=NODE,
        edge_attr=EDGE,
    ):
        ctgov = Internet("ClinicalTrials.gov\nAPI v2")
        vocab = Internet("NLM RxNav /\nNCI EVS")
        reader = User("Reader")

        with Cluster("Orchestration and operations"):
            schedule = EventbridgeScheduler("EventBridge Scheduler\nweekdays")
            flow = StepFunctions("Step Functions\nruns steps 1-5")
            dlq = SQS("SQS DLQ\nstudies that keep failing")
            logs = Cloudwatch("CloudWatch\nlogs, metrics, alarms")
            alerts = SNS("SNS alerts")
            budgets = Budgets("AWS Budgets")
            trail = Cloudtrail("CloudTrail\naudit")

        with Cluster("1 Ingest"):
            fetch = Lambda("fetch\nstrip contacts")
            raw = S3("raw bucket")

        with Cluster("2 Enrich"):
            enrich = Lambda("enrich + validate")
            with Cluster("Amazon Bedrock (Claude)"):
                bedrock = Bedrock("on-demand\ndaily set")
                batch = Bedrock("batch\nbackfills")
            cache = S3("LLM cache\nby input hash")

        with Cluster("Review (people)"):
            review = S3("review reports")
            reviewer = User("Reviewer")
            repo = Github("GitHub\ncode + config")
            pipeline = Codepipeline("CodePipeline")

        with Cluster("3-5 Build, check, publish"):
            build_ds = Codebuild("3 CodeBuild\nbuild dataset")
            gate = Lambda("4 validate\ndataset")
            publish = Lambda("5 publish\npointer switch")

        with Cluster("Serve"):
            site = S3("site bucket\nversioned data")
            cdn = CloudFront("CloudFront\nOAC + WAF")
            dns = Route53("Route 53")

        # Main data flow, left to right
        schedule >> Edge(color=OPS) >> flow >> Edge(label="runs", color=OPS) >> fetch
        ctgov >> Edge(label="updated since\nwatermark", color=INGEST) >> fetch >> Edge(color=INGEST) >> raw
        raw >> Edge(color=ENRICH) >> enrich
        enrich >> Edge(color=ENRICH) >> bedrock
        enrich >> Edge(color=ENRICH, style="dashed") >> batch
        vocab >> Edge(label="drug ids", color=ENRICH, style="dashed") >> enrich
        enrich >> Edge(color=ENRICH) >> cache
        cache >> Edge(color=PUBLISH) >> build_ds >> Edge(color=PUBLISH) >> gate
        gate >> Edge(label="pass", color=PUBLISH) >> publish
        build_ds >> Edge(label="new version", color=PUBLISH) >> site
        publish >> Edge(label="current.json", color=PUBLISH) >> site
        publish >> Edge(label="invalidate", color=PUBLISH, style="dashed") >> cdn
        reader >> Edge(color=SERVE) >> dns >> Edge(color=SERVE) >> cdn
        site >> Edge(label="read via OAC", color=SERVE) >> cdn

        # Review and promotion
        enrich >> Edge(color=REVIEW) >> review >> Edge(color=REVIEW) >> reviewer
        reviewer >> Edge(label="PR", color=REVIEW) >> repo >> Edge(color=REVIEW) >> pipeline
        pipeline >> Edge(label="web app", color=REVIEW) >> site

        # Failures and monitoring
        flow >> Edge(color=OPS, style="dashed") >> dlq
        flow >> Edge(color=OPS, style="dashed") >> logs >> Edge(color=OPS) >> alerts
        gate >> Edge(label="fail", color=OPS, style="dashed") >> alerts
        budgets >> Edge(color=OPS, style="dashed") >> alerts
        trail >> Edge(style="invis") >> logs


if __name__ == "__main__":
    build()
