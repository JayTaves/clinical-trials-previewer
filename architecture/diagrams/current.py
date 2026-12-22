"""The current proof-of-concept flow, with the AWS service each piece stands in for.

Renders architecture/current.png. Needs Graphviz (`dot`) on PATH:

    uv run --group diagrams python architecture/diagrams/current.py
"""

from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.onprem.ci import GithubActions
from diagrams.onprem.client import Client, User
from diagrams.onprem.network import Internet
from diagrams.onprem.vcs import Github
from diagrams.programming.flowchart import Document, MultipleDocuments
from diagrams.programming.language import Python

OUT = Path(__file__).resolve().parents[1] / "current"

GRAPH = {"fontsize": "22", "pad": "0.4", "nodesep": "0.6", "ranksep": "1.0", "labelloc": "t"}
NODE = {"fontsize": "12"}
EDGE = {"fontsize": "11"}

LOCAL, LLM, PUBLISH, SERVE = "#1f77b4", "#9467bd", "#2ca02c", "#ff7f0e"


def build(show: bool = False) -> None:
    with Diagram(
        "Clinical Trial Explorer: current flow (AWS stand-ins in brackets)",
        filename=str(OUT),
        outformat="png",
        show=show,
        direction="LR",
        graph_attr=GRAPH | {"splines": "spline", "newrank": "true"},
        node_attr=NODE,
        edge_attr=EDGE,
    ):
        ctgov = Internet("ClinicalTrials.gov\nAPI v2")
        claude = Internet("Claude API\n[Bedrock]")
        vocab = Internet("NLM RxNav /\nNCI EVS")
        reader = User("Reader's browser")

        with Cluster("Developer laptop  [EventBridge + Step Functions: run by hand]"):
            laptop = Client("developer")
            fetch = Python("pipeline fetch\n[fetch Lambda]")
            enrich = Python("pipeline enrich\n[enrich Lambda]")
            review = Python("pipeline review\n[review reports]")

        with Cluster("Files committed to git"):
            raw = MultipleDocuments("data/raw/ctgov\n[S3 raw bucket]")
            cache = MultipleDocuments("data/llm-cache\n[S3 LLM cache]")
            config = Document("pipeline/config/\n[review queue +\npromoted lists]")

        with Cluster("GitHub"):
            repo = Github("repo, main branch\n[S3 + CodePipeline source]")
            actions = GithubActions("Actions: pytest, build,\nnpm test, vite build\n[CodeBuild + dataset check]")
            pages = Github("GitHub Pages\n[S3 site bucket + CloudFront]")

        laptop >> Edge(label="runs by hand", color=LOCAL) >> fetch
        # "<<" keeps the layout of fetch -> API but draws the arrow into fetch: the data comes from the API.
        fetch << Edge(label="SCLC universe +\n291 records", color=LOCAL) << ctgov
        fetch >> Edge(label="contacts stripped", color=LOCAL) >> raw
        laptop >> Edge(color=LOCAL) >> enrich
        raw >> Edge(label="read", color=LLM, style="dashed") >> enrich
        enrich >> Edge(label="sample studies,\nuncached tasks", color=LLM) >> claude
        enrich >> Edge(label="results by input hash", color=LLM) >> cache
        laptop >> Edge(label="pipeline drugs", color=LLM, style="dashed") >> vocab
        vocab >> Edge(label="drug_codes.json", color=LLM, style="dashed") >> config
        cache >> Edge(color=LLM, style="dashed") >> review
        review >> Edge(label="report -> edit YAML\nin a PR", color=LLM) >> config

        raw >> Edge(label="git push", color=PUBLISH) >> repo
        cache >> Edge(color=PUBLISH) >> repo
        config >> Edge(color=PUBLISH) >> repo
        repo >> Edge(label="push to main", color=PUBLISH) >> actions
        actions >> Edge(label="web/dist with\ndata/*.json", color=PUBLISH) >> pages
        reader >> Edge(label="HTTPS GET", color=SERVE) >> pages


if __name__ == "__main__":
    build()
