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
    with Diagram(
        "Clinical Trial Explorer: production on AWS",
        filename=str(OUT),
        outformat="png",
        show=show,
        direction="LR",
        curvestyle="curved",
        graph_attr=GRAPH,
        node_attr=NODE,
        edge_attr=EDGE,
    ):
        ctgov = Internet("ClinicalTrials.gov\nAPI v2")
        vocab = Internet("NLM RxNav /\nNCI EVS")
        reviewer = User("Reviewer")
        reader = User("Reader's browser")

        with Cluster("Ops"):
            schedule = EventbridgeScheduler("EventBridge Scheduler\nweekdays")
            flow = StepFunctions("Step Functions\ndaily-refresh")
            logs = Cloudwatch("CloudWatch\nlogs, metrics, alarms")
            alerts = SNS("SNS\nalerts")
            dlq = SQS("SQS DLQ\nfailed studies")
            budgets = Budgets("AWS Budgets")
            trail = Cloudtrail("CloudTrail")

        with Cluster("Ingest"):
            fetch = Lambda("fetch\n(strip contacts)")
            raw = S3("raw bucket\nctgov records")

        with Cluster("Enrich"):
            enrich = Lambda("enrich + validate\n(Map over studies)")
            bedrock = Bedrock("Bedrock\non-demand")
            batch = Bedrock("Bedrock\nbatch inference")
            cache = S3("LLM cache\nby input hash")
            review = S3("review reports\n(private)")

        with Cluster("Publish"):
            build_ds = Codebuild("CodeBuild\nbuild dataset")
            gate = Lambda("validate\ndataset")
            publish = Lambda("publish\n(pointer switch)")
            site_build = Codepipeline("CodePipeline\nsite + config")
            repo = Github("GitHub repo\ncode + config")

        with Cluster("Serve"):
            dns = Route53("Route 53")
            cdn = CloudFront("CloudFront\n(OAC)")
            waf = WAF("WAF")
            site = S3("site bucket\nversioned data")

        # Scheduled ingest
        schedule >> Edge(label="daily trigger", color=INGEST) >> flow
        flow >> Edge(label="1 fetch", color=INGEST) >> fetch
        fetch >> Edge(label="studies updated\nsince watermark", color=INGEST) >> ctgov
        fetch >> Edge(label="records", color=INGEST) >> raw

        # Enrichment
        flow >> Edge(label="2 changed tasks", color=ENRICH) >> enrich
        raw >> Edge(label="read", color=ENRICH, style="dashed") >> enrich
        enrich >> Edge(label="hash hit? skip", color=ENRICH) >> cache
        enrich >> Edge(label="daily set\n+ repairs", color=ENRICH) >> bedrock
        flow >> Edge(label="backfill /\nprompt change", color=ENRICH) >> batch
        batch >> Edge(label="JSONL results\n-> validate", color=ENRICH, style="dashed") >> enrich
        enrich >> Edge(label="drug names", color=ENRICH, style="dashed") >> vocab
        enrich >> Edge(label="flags, fit issues,\nproposals", color=REVIEW) >> review

        # Build and publish
        flow >> Edge(label="3 build", color=PUBLISH) >> build_ds
        cache >> Edge(color=PUBLISH, style="dashed") >> build_ds
        build_ds >> Edge(label="data/v/<id>/", color=PUBLISH) >> site
        flow >> Edge(label="4 check", color=PUBLISH) >> gate
        gate >> Edge(label="5 pass", color=PUBLISH) >> publish
        publish >> Edge(label="current.json", color=PUBLISH) >> site
        publish >> Edge(label="invalidate", color=PUBLISH) >> cdn

        # Human review and promotion
        review >> Edge(label="report", color=REVIEW) >> reviewer
        reviewer >> Edge(label="PR: promote tags,\nconcepts", color=REVIEW) >> repo
        repo >> Edge(label="merge to main", color=REVIEW) >> site_build
        site_build >> Edge(label="web app", color=REVIEW) >> site
        site_build >> Edge(label="targeted re-run", color=REVIEW, style="dashed") >> flow

        # Reader requests
        reader >> Edge(label="HTTPS", color=SERVE) >> dns
        dns >> Edge(color=SERVE) >> cdn
        waf >> Edge(color=SERVE, style="dotted") >> cdn
        cdn >> Edge(label="GET (OAC only)", color=SERVE) >> site

        # Failures and monitoring
        flow >> Edge(label="items that\nkeep failing", color=OPS, style="dashed") >> dlq
        flow >> Edge(label="logs, metrics", color=OPS, style="dashed") >> logs
        gate >> Edge(label="fail: no publish", color=OPS, style="dashed") >> alerts
        logs >> Edge(label="alarms", color=OPS) >> alerts
        budgets >> Edge(label="spend alert", color=OPS, style="dashed") >> alerts
        trail >> Edge(color=OPS, style="invis") >> logs


if __name__ == "__main__":
    build()
