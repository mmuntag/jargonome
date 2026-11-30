"""Download and normalize accepted-paper metadata from the conference virtual sites.

Every venue exposes the same schema at
``https://{conf}.cc/static/virtual/data/{conf}-{year}-orals-posters.json``,
so one loader covers every conference-year.  Up to 2025 that file carries the
abstracts inline; from 2026 they live in a sibling ``-abstracts.json`` keyed by
paper id.
"""

import json
import re
import urllib.request
from pathlib import Path

CONFS = ["ICLR", "ICML", "NeurIPS"]
YEARS = list(range(2021, 2027))
SRC = "https://{c}.cc/static/virtual/data/{c}-{y}-orals-posters.json"
ABSTRACTS = "https://{c}.cc/static/virtual/data/{c}-{y}-abstracts.json"
CACHE = Path(__file__).parent / "cache"

UNSPECIFIED = "Unspecified"

# The venues publish a paper's subject as "Area->Subarea" (NeurIPS 2023 uses "/"),
# all but two of the conference-years share the same top-level areas.
# This one was renamed in 2025; the same area either way.
RENAMES = {"miscellaneous aspects of machine learning": "General Machine Learning"}

# NeurIPS 2024 and 2025 are the exception: they published a *subarea* as the top-level
# label ("Computer Vision" where the others say "Applications->Computer Vision"),
# sometimes with a finer split of their own after the arrow.  Each such label is folded
# back onto the (area, subarea) pair the other conference-years use, and the finer
# split is dropped.  Without this, selecting "Applications" would show a hole in 2024.
PROMOTED = {
    "computer vision": ("Applications", "Computer Vision"),
    "language": ("Applications", "Language, Speech and Dialog"),
    "robotics": ("Applications", "Robotics"),
    "time series": ("Applications", "Time Series"),
    "computational biology": ("Applications", "Genetics, Cell Biology, etc"),
    "physical models": ("Applications", "Physics"),
    "neuroscience, cognitive science":
        ("Applications", "Neuroscience, Cognitive Science"),
    "human-computer interaction": ("Applications", "Human-Computer Interaction"),
    "generative models": ("Deep Learning", "Generative Models and Autoencoders"),
    "graph neural networks": ("Deep Learning", "Graph Neural Networks"),
    "multimodal models": ("Deep Learning", "Multimodal Models"),
    "trustworthy machine learning": ("Social Aspects", "Trustworthy Machine Learning"),
    "interpretability":
        ("Social Aspects", "Accountability, Transparency and Interpretability"),
    "privacy":
        ("Social Aspects", "Privacy-preserving Statistics and Machine Learning"),
    "fairness": ("Social Aspects", "Fairness, Equity, Justice and Safety"),
    "learning theory": ("Theory", "Learning Theory"),
    "causality": ("General Machine Learning", "Causality"),
    "online learning":
        ("General Machine Learning", "Online Learning, Active Learning and Bandits"),
    "statistical methods": ("Probabilistic Methods", "Statistical Methods"),
    "datasets and benchmarks": ("Data-centric AI", "Datasets and Benchmarks"),
}

# The same subarea, spelled differently from one year to the next.
SUBAREA_RENAMES = {
    "accountability, transparency, and interpretability":
        "Accountability, Transparency and Interpretability",
    "batch/offline": "Batch Offline",
    "health / medicine": "Health",
    "genetics, cell biology, health, etc": "Genetics, Cell Biology, etc",
    "fairness": "Fairness, Equity, Justice and Safety",
    "privacy": "Privacy-preserving Statistics and Machine Learning",
    "other representation learning": "Representation Learning",
}


def _topic(topic):
    """The paper's (area, subarea), each Unspecified where the venue published none."""
    if not topic:
        return UNSPECIFIED, UNSPECIFIED
    parts = [s.strip() for s in re.split(r"->|/", topic, maxsplit=1)]
    head, tail = parts[0], parts[1] if len(parts) > 1 else ""
    if head.lower() in PROMOTED:
        return PROMOTED[head.lower()]
    return (
        RENAMES.get(head.lower(), head),
        SUBAREA_RENAMES.get(tail.lower(), tail) if tail else UNSPECIFIED,
    )


def _normalize(rec, conf, year):
    kind = (rec.get("eventtype") or "poster").lower()
    area, subarea = _topic(rec.get("topic"))
    return {
        "id": f"{conf}{year}-{rec['id']}",
        "title": " ".join(rec["name"].split()),
        "authors": [a["fullname"] for a in rec["authors"]],
        "abstract": " ".join((rec.get("abstract") or "").split()),
        # paper_pdf_url is the OpenReview forum link where present, otherwise
        # the paper's own page on the virtual site.
        "url": rec.get("paper_pdf_url")
        or f"https://{conf.lower()}.cc/virtual/{year}/{kind}/{rec['id']}",
        "area": area,
        "subarea": subarea,
        "conf": conf,
        "year": year,
    }


def _get(url):
    with urllib.request.urlopen(url) as r:
        return json.load(r)


def fetch(force=False):
    """Download each conference-year once, keeping only the fields we use.

    A venue puts the year on its site well before the papers: in August 2026 NeurIPS
    served an empty list, and ICML only the first page of its 6797 accepted papers.
    Both are skipped until the full listing is up, so no half-published year ever
    reaches the index.
    """
    CACHE.mkdir(exist_ok=True)
    for conf in CONFS:
        for year in YEARS:
            out = CACHE / f"{conf}-{year}.json"
            if out.exists() and not force:
                print(f"  {conf} {year}: cached")
                continue
            raw = _get(SRC.format(c=conf.lower(), y=year))
            if not raw["results"] or raw["next"]:
                n = len(raw["results"])
                print(f"  {conf} {year}: {n} of {raw['count']} papers up, skipped")
                continue
            # 2026 moved the abstracts out into their own file.
            if not any(rec.get("abstract") for rec in raw["results"]):
                texts = _get(ABSTRACTS.format(c=conf.lower(), y=year))
                for rec in raw["results"]:
                    rec["abstract"] = texts.get(str(rec["id"]), "")
            papers = [_normalize(rec, conf, year) for rec in raw["results"]]
            out.write_text(json.dumps(papers))
            print(f"  {conf} {year}: {len(papers)} papers")


def _rank(paper):
    """Prefer the row carrying an OpenReview link; break ties on id, for determinism."""
    return ("openreview.net" not in paper["url"], paper["id"])


def load():
    """All cached papers, deduplicated, in a fixed order.

    Every oral is listed a second time as a poster, so ~8% of the raw rows are the
    same paper twice.  Left in, they would inflate every count.
    """
    best = {}
    for f in sorted(CACHE.glob("*.json")):
        for p in json.loads(f.read_text()):
            key = (p["conf"], p["year"], p["title"].lower())
            if key not in best or _rank(p) < _rank(best[key]):
                best[key] = p
    return sorted(best.values(), key=lambda p: p["id"])
