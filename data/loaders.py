"""Download and normalize accepted-paper metadata from the conference virtual sites.

Every venue exposes the same schema at
``https://{conf}.cc/static/virtual/data/{conf}-{year}-orals-posters.json``,
so one loader covers all 15 conference-years.
"""

import json
import re
import urllib.request
from pathlib import Path

CONFS = ["ICLR", "ICML", "NeurIPS"]
YEARS = list(range(2021, 2026))
SRC = "https://{c}.cc/static/virtual/data/{c}-{y}-orals-posters.json"
CACHE = Path(__file__).parent / "cache"

UNSPECIFIED = "Unspecified"

# The venues publish a paper's subject as "Area->Subarea" (NeurIPS 2023 uses "/"),
# and fourteen of the fifteen conference-years share the same top-level areas.
# NeurIPS 2024 is the exception: it published the subarea on its own, so its labels
# are folded back onto the shared taxonomy here.  Without this, selecting
# "Applications" would show a hole in 2024, where the vision papers say
# "Computer Vision" instead of "Applications->Computer Vision".
ALIASES = {
    "computer vision": "Applications",
    "language": "Applications",
    "robotics": "Applications",
    "time series": "Applications",
    "computational biology": "Applications",
    "physical models": "Applications",
    "neuroscience, cognitive science": "Applications",
    "human-computer interaction": "Applications",
    "generative models": "Deep Learning",
    "graph neural networks": "Deep Learning",
    "multimodal models": "Deep Learning",
    "trustworthy machine learning": "Social Aspects",
    "interpretability": "Social Aspects",
    "privacy": "Social Aspects",
    "fairness": "Social Aspects",
    "learning theory": "Theory",
    "causality": "General Machine Learning",
    "online learning": "General Machine Learning",
    "statistical methods": "Probabilistic Methods",
    "datasets and benchmarks": "Data-centric AI",
    # Renamed in 2025; the same area either way.
    "miscellaneous aspects of machine learning": "General Machine Learning",
}


def _area(topic):
    """The paper's primary area, or Unspecified where the venue published none."""
    if not topic:
        return UNSPECIFIED
    head = re.split(r"->|/", topic)[0].strip()
    return ALIASES.get(head.lower(), head)


def _normalize(rec, conf, year):
    kind = (rec.get("eventtype") or "poster").lower()
    return {
        "id": f"{conf}{year}-{rec['id']}",
        "title": " ".join(rec["name"].split()),
        "authors": [a["fullname"] for a in rec["authors"]],
        "abstract": " ".join((rec.get("abstract") or "").split()),
        # paper_pdf_url is the OpenReview forum link where present, otherwise
        # the paper's own page on the virtual site.
        "url": rec.get("paper_pdf_url")
        or f"https://{conf.lower()}.cc/virtual/{year}/{kind}/{rec['id']}",
        "area": _area(rec.get("topic")),
        "conf": conf,
        "year": year,
    }


def fetch(force=False):
    """Download each conference-year once, keeping only the fields we use."""
    CACHE.mkdir(exist_ok=True)
    for conf in CONFS:
        for year in YEARS:
            out = CACHE / f"{conf}-{year}.json"
            if out.exists() and not force:
                print(f"  {conf} {year}: cached")
                continue
            with urllib.request.urlopen(SRC.format(c=conf.lower(), y=year)) as r:
                raw = json.load(r)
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
