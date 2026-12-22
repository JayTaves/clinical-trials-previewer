"""Production AWS architecture for the Clinical Trial Explorer.

Renders architecture/production.png. Needs Graphviz (`dot`) on PATH:

    uv run --group diagrams python architecture/diagrams/production.py
"""

from pathlib import Path

from diagrams import Cluster, Diagram, Edge, Node
from diagrams.aws.compute import Lambda
from diagrams.aws.devtools import Codebuild, Codepipeline
from diagrams.aws.general import User
from diagrams.aws.integration import EventbridgeScheduler, SQS, StepFunctions
from diagrams.aws.ml import Bedrock
from diagrams.aws.network import CloudFront, Route53
from diagrams.aws.security import WAF
from diagrams.aws.storage import S3
from diagrams.onprem.network import Internet
from diagrams.onprem.vcs import Git

OUT = Path(__file__).resolve().parents[1] / "production"

GRAPH = {"fontsize": "48", "fontcolor": "#000000", "pad": "0.4", "nodesep": "1.0", "ranksep": "1.8", "labelloc": "t"}
NODE = {"fontsize": "30", "fontcolor": "#000000", "imagepos": "tc"}
EDGE = {"fontsize": "27", "fontcolor": "#000000"}

# The library's own defaults are small gray text with little room under each icon; override them so the
# diagram stays legible when shown at page width.
Edge._default_edge_attrs = {"fontcolor": "#000000", "fontname": "Sans-Serif", "fontsize": EDGE["fontsize"]}
Node._height = 2.3
_node_init = Node.__init__


def _roomy_init(self, label="", *args, **kwargs):
    _node_init(self, label, *args, **kwargs)
    if "height" in self._attrs:  # icons only: 0.5in per label line instead of 0.4in
        self._attrs["height"] = str(self._height + 0.5 * label.count("\n"))
        self._attrs["fontsize"] = NODE["fontsize"]


Node.__init__ = _roomy_init
CLUSTER = {"fontsize": "32", "fontcolor": "#000000"}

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

        # Logging, alarms, audit and cost alerts (CloudWatch, SNS, CloudTrail, AWS Budgets) apply to every service,
        # so the plan describes them in text rather than drawing them here.
        with Cluster("Orchestration", graph_attr=CLUSTER):
            schedule = EventbridgeScheduler("EventBridge\nScheduler\nweekdays")
            flow = StepFunctions("Step Functions\nruns steps 1-5")
            dlq = SQS("SQS DLQ\nstudies that\nkeep failing")

        with Cluster("1 Ingest", graph_attr=CLUSTER):
            fetch = Lambda("fetch\nstrip contacts")
            raw = S3("raw bucket")

        with Cluster("2 Enrich", graph_attr=CLUSTER):
            enrich = Lambda("enrich + validate")
            with Cluster("Amazon Bedrock (Claude)", graph_attr=CLUSTER):
                bedrock = Bedrock("on-demand\ndaily set")
                batch = Bedrock("batch\nbackfills")
            cache = S3("LLM cache\nby input hash")

        with Cluster("Review (people)", graph_attr=CLUSTER):
            review = S3("review reports")
            reviewer = User("Reviewer")
            repo = Git("Git repo\n(GitHub today)\ncode + config")
            pipeline = Codepipeline("CodePipeline")

        with Cluster("3-5 Build, check, publish", graph_attr=CLUSTER):
            build_ds = Codebuild("3 CodeBuild\nbuild dataset")
            gate = Lambda("4 validate\ndataset")
            publish = Lambda("5 publish\npointer switch")

        with Cluster("Serve", graph_attr=CLUSTER):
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

        # Failures
        flow >> Edge(color=OPS, style="dashed") >> dlq


if __name__ == "__main__":
    build()
