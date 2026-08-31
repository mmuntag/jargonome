"""mlconcepts -- which ideas the ML community talked about, 2021-2026.

    python mlconcepts.py fetch    download ICLR/ICML/NeurIPS paper metadata
    python mlconcepts.py build    extract terms, synonyms and the paper index
    python mlconcepts.py serve    browse the result at http://localhost:8000

Runs are deterministic: same cache + same seed gives byte-identical output.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).parent))

import terms
from data import loaders

SEED = 0  # also drives the word-cloud layout, so the picture is reproducible
ROOT = Path(__file__).parent
INDEX = ROOT / "data" / "index"
SYNONYMS = ROOT / "synonyms.txt"
SUGGESTED = ROOT / "synonyms_suggested.txt"

SUB = ">"  # joins an area and one of its subareas into a single filter key
HOT = 1.5  # a term is hot/faded when its share of the papers moves by this factor
# The six label pairs a term can carry, as bit positions: each paper is sent as the
# mask of the pairs its terms fall into, which is all the page needs to count the
# papers behind any combination of the labels.
CLASSES = [f"{t} {r}" for t in ("hot", "stable", "faded")
           for r in ("ubiquitous", "niche")]


def trend(rates):
    """hot / stable / faded, from a term's share of each year's papers.

    Shares, not counts: the conferences grew from 4.4k to 13k papers a year, so
    raw counts rise for almost every term.  The first two years are compared
    against the last two, which smooths the single-year noise.  A selection with
    no complete year behind it -- a subarea only 2026 has used, say -- has nothing
    to compare and reads as stable.
    """
    if not rates:
        return "stable"
    early = sum(rates[:2]) / len(rates[:2])
    late = sum(rates[-2:]) / len(rates[-2:])
    if late >= HOT * early:
        return "hot"
    if early >= HOT * late:
        return "faded"
    return "stable"


def reach(cells, years):
    """ubiquitous / niche: is the term used at every venue, or only at some?

    Judged per year over the years the term actually appears in, so a term that
    is merely young is not called niche for the years before it existed.
    """
    live = [y for y in years if any(cells[c, y] for c in loaders.CONFS)]
    every = [y for y in live if all(cells[c, y] for c in loaders.CONFS)]
    return "ubiquitous" if 2 * len(every) >= len(live) else "niche"


SYNONYM_HEADER = """\
# Synonym list: one row per term, as `Canonical Term: variant, VARIANT, ...`.
#
# This first round lists every term on its own, with no row grouping several
# terms -- nothing is aggregated yet.  Add variants after a colon and re-run
# `build`: their papers are then merged into the canonical term.
# `synonyms_suggested.txt` holds acronym pairs found in the abstracts, as a
# starting point for filling this in.
"""


def read_synonyms():
    """{variant key: canonical key}, empty while every row is still a lone term."""
    if not SYNONYMS.exists():
        return {}
    mapping = {}
    for line in SYNONYMS.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        canonical, _, variants = line.partition(":")
        for variant in variants.split(","):
            if variant.strip():
                mapping[terms.normalize(variant)] = terms.normalize(canonical)
    return mapping


def write_synonyms(found, expansions):
    """Write the synonym list, and the acronym pairs to seed later rounds."""
    SUGGESTED.write_text(
        "# Acronyms defined in the abstracts, as `Expansion: ACRONYM, ...`.\n"
        "# Not applied automatically -- move rows into synonyms.txt to use them.\n"
        + "".join(
            f"{t['term']}: {', '.join(sorted(expansions[t['key']]))}\n"
            for t in found
            if t["key"] in expansions
        )
    )
    if SYNONYMS.exists():
        print(f"  {SYNONYMS.name}: kept (delete it to regenerate)")
        return
    SYNONYMS.write_text(SYNONYM_HEADER + "".join(f"{t['term']}:\n" for t in found))


def build():
    papers = loaders.load()
    print(f"{len(papers)} papers")
    found, expansions = terms.extract(papers)
    print(f"{len(found)} terms")

    synonyms = read_synonyms()
    canonical = {t["key"]: synonyms.get(t["key"], t["key"]) for t in found}
    postings = terms.occurrences(papers, canonical)

    # Merge each term into its canonical form; a no-op until synonyms.txt is filled in.
    merged = defaultdict(set)
    is_acronym = defaultdict(bool)
    for t in found:
        target = canonical[t["key"]]
        merged[target].update(postings[t["key"]])
        is_acronym[target] |= t["acronym"]
    names = {t["key"]: t["term"] for t in found}
    if len(merged) < len(found):
        print(f"  {len(found) - len(merged)} terms merged by synonyms.txt")

    index = [
        {
            "key": key,
            "term": names.get(key, key),
            "count": len(idxs),
            "acronym": is_acronym[key],
            "papers": sorted(idxs),
        }
        for key, idxs in merged.items()
    ]
    index.sort(key=lambda t: (-t["count"], t["key"]))

    INDEX.mkdir(exist_ok=True)
    (INDEX / "terms.json").write_text(json.dumps(index))
    (INDEX / "papers.json").write_text(
        json.dumps(
            [
                {
                    k: p[k]
                    for k in ("title", "authors", "url", "area", "subarea",
                              "conf", "year")
                }
                for p in papers
            ]
        )
    )
    write_synonyms(found, expansions)
    print(f"  wrote {INDEX}/terms.json, {INDEX}/papers.json")


class Handler(BaseHTTPRequestHandler):
    """Serves the page and three JSON endpoints over the in-memory index."""

    def do_GET(self):
        route = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(route.query).items()}
        if route.path == "/":
            return self._send(
                (ROOT / "web" / "index.html").read_bytes(), "text/html; charset=utf-8"
            )
        if route.path == "/api/terms":
            # Counts, trend and reach are all recomputed over the chosen areas, so
            # the cloud, the plot and the paper list describe the same papers.
            keep = self._selected(query)
            venues = Counter(
                (p["conf"], p["year"]) for p, k in zip(self.papers, keep) if k
            )
            totals = {y: sum(venues[c, y] for c in loaders.CONFS) for y in self.rated}
            # The early years carry no primary area, so an area filter leaves them
            # empty: trends are read over the years the selection has papers in,
            # and reach only over the years it has papers at every venue.
            years = [y for y in self.rated if totals[y]]
            full = [y for y in years if all(venues[c, y] for c in loaders.CONFS)]
            found = []
            masks = [0] * len(self.papers)
            for t in self.terms:
                cells = Counter()
                for i in t["papers"]:
                    if keep[i]:
                        p = self.papers[i]
                        cells[p["conf"], p["year"]] += 1
                if not cells:
                    continue
                rates = [
                    sum(cells[c, y] for c in loaders.CONFS) / totals[y] for y in years
                ]
                label = {"trend": trend(rates), "reach": reach(cells, full)}
                bit = 1 << CLASSES.index(f"{label['trend']} {label['reach']}")
                for i in t["papers"]:
                    if keep[i]:
                        masks[i] |= bit
                found.append(
                    {"key": t["key"], "term": t["term"], "acronym": t["acronym"],
                     "count": sum(cells.values()), **label}
                )
            found.sort(key=lambda t: (-t["count"], t["key"]))
            return self._json(
                {
                    "seed": SEED,
                    "confs": loaders.CONFS,
                    "years": self.years,
                    "areas": self.areas,
                    "papers": sum(keep),
                    "classes": CLASSES,
                    # Papers per mask; those using no term at all are left out.
                    "masks": Counter(m for m in masks if m),
                    "terms": found,
                }
            )
        if route.path == "/api/series":
            # Papers per (conference, year) for one term -- the line plot.
            keep = self._selected(query)
            counts = defaultdict(int)
            for i in self.by_key[query["key"]]["papers"]:
                p = self.papers[i]
                counts[f"{p['conf']} {p['year']}"] += keep[i]
            # null, not 0, for a year the venue has not published: the line breaks
            # there instead of diving to the axis.
            return self._json(
                {
                    conf: [counts[f"{conf} {y}"] if (conf, y) in self.published
                           else None for y in self.years]
                    for conf in loaders.CONFS
                }
            )
        if route.path == "/api/papers":
            # The papers behind one point of the line plot.
            keep = self._selected(query)
            hits = [
                self.papers[i]
                for i in self.by_key[query["key"]]["papers"]
                if keep[i]
                and self.papers[i]["conf"] == query["conf"]
                and self.papers[i]["year"] == int(query["year"])
            ]
            hits.sort(key=lambda p: p["title"])
            return self._json(hits)
        self.send_error(404)

    def _selected(self, query):
        """Per-paper 0/1 membership of the request.

        No `areas` means every area; an area named in no `subs` key keeps all of its
        subareas, so the page only has to send the areas it actually narrowed.
        """
        areas = set(query.get("areas", "").split("|"))
        subs = set(query.get("subs", "").split("|"))
        narrowed = {key.split(SUB)[0] for key in subs if key}
        return [
            int(("areas" not in query or p["area"] in areas)
                and (p["area"] not in narrowed
                     or f"{p['area']}{SUB}{p['subarea']}" in subs))
            for p in self.papers
        ]

    def _json(self, payload):
        self._send(json.dumps(payload).encode(), "application/json")

    def _send(self, body, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def serve(port):
    Handler.terms = json.loads((INDEX / "terms.json").read_text())
    Handler.papers = json.loads((INDEX / "papers.json").read_text())
    Handler.by_key = {t["key"]: t for t in Handler.terms}
    Handler.years = sorted({p["year"] for p in Handler.papers})
    Handler.published = {(p["conf"], p["year"]) for p in Handler.papers}
    # A term's share of a year is only comparable where every venue has published:
    # 2026 is ICLR alone so far, so its papers count in the cloud, the plot and the
    # lists, but the hot/faded reading stops at the last year all three are in.
    Handler.rated = [y for y in Handler.years
                     if all((c, y) in Handler.published for c in loaders.CONFS)]
    counts = Counter((p["area"], p["subarea"]) for p in Handler.papers)
    grouped = defaultdict(list)
    for (area, sub), n in counts.items():
        grouped[area].append({"name": sub, "count": n})
    # Biggest first, at both levels; whatever the venue left unlabelled goes last.
    rank = lambda e: (e["name"] == loaders.UNSPECIFIED, -e["count"], e["name"])
    Handler.areas = sorted(
        (
            {
                "name": area,
                "count": sum(s["count"] for s in subs),
                "subareas": sorted(subs, key=rank),
            }
            for area, subs in grouped.items()
        ),
        key=rank,
    )
    print(f"{len(Handler.terms)} terms over {len(Handler.papers)} papers")
    print(f"{len(Handler.areas)} primary areas, {len(counts)} subareas")
    print(f"http://localhost:{port}")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    fetch = sub.add_parser("fetch", help="download paper metadata")
    fetch.add_argument("--force", action="store_true", help="re-download cached years")
    sub.add_parser("build", help="extract terms and build the index")
    web = sub.add_parser("serve", help="browse the index")
    web.add_argument("--port", type=int, default=8000)

    args = parser.parse_args()
    if args.command == "fetch":
        loaders.fetch(args.force)
    elif args.command == "build":
        build()
    else:
        serve(args.port)


if __name__ == "__main__":
    main()
