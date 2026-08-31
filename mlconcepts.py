"""mlconcepts -- which ideas the ML community talked about, 2021-2026.

    python mlconcepts.py fetch    download ICLR/ICML/NeurIPS paper metadata
    python mlconcepts.py build    extract terms, synonyms and the static web/ payload
    python mlconcepts.py serve    preview web/ at http://localhost:8000

Runs are deterministic: same cache + same seed gives byte-identical output.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import terms
from data import loaders

SEED = 0  # also drives the word-cloud layout, so the picture is reproducible
ROOT = Path(__file__).parent
WEB = ROOT / "web" / "data"   # the static payload the page is built from
SYNONYMS = ROOT / "synonyms.txt"
SUGGESTED = ROOT / "synonyms_suggested.txt"

SUB = ">"  # joins an area and one of its subareas into a single filter key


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

    export(papers, index)
    write_synonyms(found, expansions)


def areas_of(papers):
    """The primary areas, each with its subareas, biggest first at both levels."""
    counts = Counter((p["area"], p["subarea"]) for p in papers)
    grouped = defaultdict(list)
    for (area, sub), n in counts.items():
        grouped[area].append({"name": sub, "count": n})
    # Whatever the venue left unlabelled goes last.
    rank = lambda e: (e["name"] == loaders.UNSPECIFIED, -e["count"], e["name"])
    return sorted(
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


def export(papers, index):
    """Write the static files web/ is a plain directory of.

    The page does its own filtering, so it needs every paper's (area, subarea),
    conference and year up front -- sent as three arrays of small integers -- plus
    the term postings.  Titles, authors and URLs are the bulk of the data and are
    only ever read one point of the plot at a time, so they go into one file per
    conference-year, fetched on the click that needs them.
    """
    areas = areas_of(papers)
    pairs = [f"{a['name']}{SUB}{s['name']}" for a in areas for s in a["subareas"]]
    pair_id = {key: i for i, key in enumerate(pairs)}
    years = sorted({p["year"] for p in papers})
    published = {(p["conf"], p["year"]) for p in papers}

    (WEB / "papers").mkdir(parents=True, exist_ok=True)
    (WEB / "index.json").write_text(
        json.dumps(
            {
                "seed": SEED,
                "confs": loaders.CONFS,
                "years": years,
                # Which venues have published which year at all: 2026 is ICLR alone
                # so far, and the plot breaks its line rather than drawing a zero.
                "published": [
                    [int((c, y) in published) for y in years] for c in loaders.CONFS
                ],
                "areas": areas,
                "pairs": pairs,
                "papers": {
                    "pair": [pair_id[f"{p['area']}{SUB}{p['subarea']}"] for p in papers],
                    "conf": [loaders.CONFS.index(p["conf"]) for p in papers],
                    "year": [years.index(p["year"]) for p in papers],
                },
                "terms": [
                    {k: t[k] for k in ("key", "term", "acronym", "papers")}
                    for t in index
                ],
            }
        )
    )
    shards = defaultdict(dict)
    for i, p in enumerate(papers):
        shards[f"{p['conf']}-{p['year']}"][i] = {
            k: p[k] for k in ("title", "authors", "url")
        }
    for name, shard in sorted(shards.items()):
        (WEB / "papers" / f"{name}.json").write_text(json.dumps(shard))
    print(f"  wrote {WEB}/index.json and {len(shards)} paper files")


def serve(port):
    """Preview web/ exactly as GitHub Pages would publish it: static files only."""
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT / "web"))
    print(f"http://localhost:{port}")
    HTTPServer(("127.0.0.1", port), handler).serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    fetch = sub.add_parser("fetch", help="download paper metadata")
    fetch.add_argument("--force", action="store_true", help="re-download cached years")
    sub.add_parser("build", help="extract terms and write web/data")
    web = sub.add_parser("serve", help="preview web/ locally")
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
