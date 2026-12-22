"""The current proof-of-concept flow, drawn on the production diagram's layout.

Every box, step number and arrow matches architecture/diagrams/production.py, so the two pictures can be compared
side by side. Each node is relabelled with what does that job today, and each box is coloured by where it runs:
yellow on a developer's laptop (run by hand), gray on GitHub, white for outside services.

Renders architecture/current.png. Needs Graphviz (`dot`) on PATH:

    uv run --group diagrams python architecture/diagrams/current.py
"""

from pathlib import Path

from diagrams import Cluster, Diagram, Edge, Node
from diagrams.onprem.ci import GithubActions
from diagrams.onprem.client import User
from diagrams.onprem.network import Internet
from diagrams.onprem.vcs import Github
from diagrams.programming.flowchart import Document, MultipleDocuments
from diagrams.programming.language import Python

OUT = Path(__file__).resolve().parents[1] / "current"

# Same sizes and spacing as production.py, so the layouts line up.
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

# Where each box runs.
LAPTOP = {"fontsize": "32", "fontcolor": "#000000", "bgcolor": "#FFF4D6", "pencolor": "#D9A400", "penwidth": "2"}
GITHUB = {"fontsize": "32", "fontcolor": "#000000", "bgcolor": "#ECECEC", "pencolor": "#6E6E6E", "penwidth": "2"}
OUTSIDE = {"fontsize": "32", "fontcolor": "#000000", "bgcolor": "#FFFFFF", "pencolor": "#9467BD", "penwidth": "2", "style": "dashed"}

# Edge colours by flow, as in production.py.
INGEST, ENRICH, PUBLISH, SERVE, OPS, REVIEW = "#1f77b4", "#9467bd", "#2ca02c", "#ff7f0e", "#7f7f7f", "#d62728"

TITLE = (
    "Clinical Trial Explorer: proof of concept today, on the production layout\n"
    "Yellow boxes: run by hand on a laptop  ·  Gray boxes: GitHub  ·  Step numbers match the production plan"
)


def build(show: bool = False) -> None:
    with Diagram(
        TITLE,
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

        with Cluster("Orchestration · by hand", graph_attr=LAPTOP):
            schedule = User("Developer\nwhen needed")
            flow = Python("pipeline CLI\nruns steps 1-2")
            dlq = Document("failed results\nkept in cache,\nleft out\nof build")

        with Cluster("1 Ingest · laptop", graph_attr=LAPTOP):
            fetch = Python("pipeline fetch\nstrip contacts")
            raw = MultipleDocuments("data/raw/ctgov\nin git")

        with Cluster("2 Enrich · laptop", graph_attr=LAPTOP):
            enrich = Python("pipeline enrich\n+ validate")
            with Cluster("Claude (Anthropic, not Bedrock)", graph_attr=OUTSIDE):
                bedrock = Internet("Claude API\nsmall runs")
                batch = Internet("Claude Code session\nbulk runs,\nno API")
            cache = MultipleDocuments("data/llm-cache\nby input hash\nin git")

        with Cluster("Review (people) · laptop, then a GitHub PR", graph_attr=LAPTOP):
            review = Document("pipeline review\nMarkdown report")
            reviewer = User("Reviewer")
            repo = Github("GitHub repo\ncode, config,\ndata")
            pipeline = GithubActions("GitHub Actions\npages.yml")

        with Cluster("3-5 Build, check, publish · GitHub Actions", graph_attr=GITHUB):
            build_ds = Python("3 pipeline build\nbuild dataset")
            gate = GithubActions("4 pytest,\ntype check,\nnpm test")
            publish = GithubActions("5 deploy\nPages artifact")

        with Cluster("Serve · GitHub Pages", graph_attr=GITHUB):
            site = Github("Pages site\nweb app + data")
            cdn = Github("Pages CDN\nHTTPS")
            dns = Github("github.io\naddress")

        # Main data flow, left to right (same edges as production.py)
        schedule >> Edge(color=OPS) >> flow >> Edge(label="runs", color=OPS) >> fetch
        ctgov >> Edge(label="SCLC studies +\nsampled records", color=INGEST) >> fetch >> Edge(color=INGEST) >> raw
        raw >> Edge(color=ENRICH) >> enrich
        enrich >> Edge(color=ENRICH) >> bedrock
        enrich >> Edge(color=ENRICH, style="dashed") >> batch
        vocab >> Edge(label="drug ids", color=ENRICH, style="dashed") >> enrich
        enrich >> Edge(color=ENRICH) >> cache
        cache >> Edge(color=PUBLISH) >> build_ds >> Edge(color=PUBLISH) >> gate
        gate >> Edge(label="pass", color=PUBLISH) >> publish
        build_ds >> Edge(label="data files", color=PUBLISH) >> site
        publish >> Edge(label="whole site", color=PUBLISH) >> site
        publish >> Edge(label="served", color=PUBLISH, style="dashed") >> cdn
        reader >> Edge(color=SERVE) >> dns >> Edge(color=SERVE) >> cdn
        site >> Edge(label="read", color=SERVE) >> cdn

        # Review and promotion
        enrich >> Edge(color=REVIEW) >> review >> Edge(color=REVIEW) >> reviewer
        reviewer >> Edge(label="PR", color=REVIEW) >> repo >> Edge(color=REVIEW) >> pipeline
        pipeline >> Edge(label="push to main", color=REVIEW) >> site

        # Failures
        flow >> Edge(color=OPS, style="dashed") >> dlq


if __name__ == "__main__":
    build()
