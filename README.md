# jargonome

Which ideas the machine learning community actually talked about, 2021&ndash;2026.

**Live site: [marton.muntag.hu/jargonome](https://marton.muntag.hu/jargonome)** &mdash; the
built corpus, published from `master`. Nothing below is needed to look at it.

`jargonome` downloads every accepted paper from ICLR, ICML and NeurIPS across those
six years, mines the technical vocabulary out of the titles and abstracts, and builds
a static site for exploring how each term rose or fell.

- pick one or more **primary areas**, and narrow any of them to a few of its
  **subareas** &mdash; everything below is built from those papers;
- narrow the vocabulary by **trend** (hot / stable / faded) and **reach** (ubiquitous / niche);
- a **map** of every matching term, placed by how many papers use it and by how far its
  share of them moved &mdash; big to the right, hot at the top, faded at the bottom;
- click a term for a **line plot** of papers per year, one line per conference;
- click a point for the **papers** behind it, with authors and links.

## Requirements

Python &ge; 3.10 to build the data. Nothing else &mdash; the pipeline uses only the
standard library, `web/` is plain HTML and JavaScript with no build step, and the one
front-end library (Chart.js) comes from a CDN.

## Install

```sh
git clone <this repo> && cd jargonome
uv venv && source .venv/bin/activate
```

There are no packages to install; `requirements.txt` is empty by design.

## Usage

```sh
python jargonome.py fetch    # download paper metadata  (~78 MB, a few minutes)
python jargonome.py build    # extract terms, write web/data  (~3 minutes)
python jargonome.py serve    # preview web/ at http://localhost:8000
```

`fetch` skips conference-years it already has; `--force` re-downloads them, which a
cache written before the subarea was added needs once. It also skips a year the venue
has put up but not filled &mdash; see below &mdash; so re-running it is how the corpus
picks up a conference once its list is complete. `serve` is a plain static file server
over `web/` &mdash; nothing but a preview of what gets published &mdash; and takes `--port`.

## Publishing

`web/` is a static directory: one HTML file, one JSON index and one file of papers per
conference-year, all loaded over relative paths. Anything that serves files can host it.
`.github/workflows/pages.yml` deploys the directory to GitHub Pages on every push to
`master`, once *Settings &rarr; Pages &rarr; Source* is set to `GitHub Actions`. That is
what serves [marton.muntag.hu/jargonome](https://marton.muntag.hu/jargonome). The domain
belongs to the user site &mdash; `marton.muntag.hu` is a DNS `CNAME` to
`mmuntag.github.io` &mdash; so this repo, like any project site, hangs off it under its
own name. A fork gets `<user>.github.io/jargonome` with no configuration at all.

```
web/index.html            the page
web/data/index.json       areas, per-paper (area, conference, year), term postings
web/data/papers/*.json    titles, authors and links, one file per conference-year
```

There is no API: `build` writes what the page needs, and the area filters, both labels,
the term counts, the map, the plot and the paper lists are all computed in the browser.
3.6k terms over 60k papers is little enough to redo on every click. The index is 3.6 MB
(1.2 MB gzipped) and is fetched once at load; the paper files are 4.7 MB gzipped in total
and are fetched one conference-year at a time, on the click that needs one.

## Where the data comes from

Each venue publishes its accepted papers as one JSON file per year on its own site:

```
https://{conf}.cc/static/virtual/data/{conf}-{year}-orals-posters.json
```

One schema covers every conference-year, with titles, author lists and a link per paper
(the OpenReview forum where the venue provides one, otherwise the paper's page on the
conference site). Up to 2025 that file carries the abstracts inline; from 2026 they sit
in a sibling `{conf}-{year}-abstracts.json` keyed by paper id, which `fetch` pulls and
merges back in whenever the main file arrives without them.

Every oral is listed a second time as a poster, so about 8% of the raw rows are the
same paper twice; `load()` keeps one row per title per conference-year. The corpus is
**60,410 papers** from 64,564 raw rows.

**A year appears on the site before its papers do.** A venue puts up the year's file
months before it fills it &mdash; an empty list, or only the first page &mdash; so `fetch`
takes a year only when the file holds the venue's whole list (`count` rows and no `next`
page), and never caches a half-published one. All three venues are complete through
2026: ICLR 5,468, ICML 6,644 and NeurIPS 9,112 papers.

## Primary areas and subareas

The venues tag each paper with a subject as `Area->Subarea` (NeurIPS 2023 uses `/`),
and the filter offers both levels. Nothing appears until at least one area is chosen;
`All` selects every area, which is the same as no filter at all. Each chosen area then
gets a row of its subareas, following the same rule as the label filters below: with
every subarea on, the area is not narrowed at all, so the first click keeps just the
one clicked and turning the last one off goes back to all of them. Term counts, the
trend and reach labels, the plot and the paper list are all recomputed over the
selection, so the panels always describe the same set of papers.

The corpus has **11 areas and 135 subareas**. Three wrinkles in the published data are
smoothed over in `data/loaders.py`:

- **NeurIPS 2024 and 2025 publish a subarea as the top-level label**, so their vision
  papers say `Computer Vision` (2024) or `Computer Vision->Vision Models & Multimodal`
  (2025) where the other years say `Applications->Computer Vision`. `PROMOTED` folds
  each such label back onto the `(area, subarea)` pair the rest of the corpus uses, and
  drops the finer split after the arrow; without it, `Applications` would show a hole
  in 2024.
- **`Miscellaneous Aspects of Machine Learning` was renamed** `General Machine Learning`
  in 2025; `RENAMES` merges the two.
- **Subareas are respelled between years** &mdash; `Batch/Offline` and `Batch Offline`,
  `Health / Medicine` and `Health`, an Oxford comma appearing in
  `Accountability, Transparency, and Interpretability`. `SUBAREA_RENAMES` merges the
  handful of pairs that are plainly the same subarea. Genuinely one-off subareas are
  left alone, so a row like `Optimization` carries both the taxonomy the venues shared
  until 2024 and the one NeurIPS 2025 replaced it with; the chip counts show which is
  which.

**The areas only go back so far.** ICLR, ICML and NeurIPS published no area at all for
2021 and 2022, and neither ICLR nor ICML did for 2023, and of the 2026 papers ICLR left
778 untagged, ICML 685 and NeurIPS 745 &mdash; 17,059 papers, 28% of the corpus. Those sit in a selectable `Unspecified` area. Papers whose venue gave an area
but no subarea sit in an `Unspecified` subarea of that area. So any filtered plot reads
zero for the early years, which is missing metadata rather than a real absence; the page
says so above the filter. Filter on `All` (or include `Unspecified`) for a trend line
that covers all six years.

## Trend and reach

Every term carries one label from each of two groups, so the groups partition the
vocabulary and "all on" is the same as no filter: clicking a label keeps only its
terms, clicking it again drops the filter, and a group is never left empty. Each
label's count is taken under the other group's filter, so the counts in a row always
add up to the terms currently on the map. Both labels are read off the term's
paper counts per conference and year &mdash; `trend()` and `reach()` in `web/index.html` are
the whole definition &mdash; and both are recomputed over the chosen areas, like the
counts themselves.

**Trend** compares the term's *share* of the papers in the first two years against the
last two. Shares, not counts: the three conferences grew from 4.4k papers in 2021 to
21k in 2026, so raw counts rise for nearly every term. The share is *macro-averaged*
over the venues &mdash; each conference's own share computed separately, then the three
averaged with equal weight &mdash; rather than pooled into one ratio, because the mix of
venues moved as well as their size: ICLR went from 20% of the papers in 2021&ndash;22 to
27% in 2025&ndash;26 while NeurIPS fell from 55% to 44%. Pooled, that drift alone is a
factor of 1.34 for an ICLR-flavoured term and 0.80 for a NeurIPS-flavoured one, most of
the way to a label by itself; it read `robotic manipulation` and `anomaly detection` as
hot and `Bellman` as fading when within each venue they held steady, and called the rise
of `synthetic data` and `uncertainty quantification` stable. Weighting the venues
equally removes it, and moves 272 of the 3,616 terms. A move of 1.5&times; either way
makes a term `hot` or `faded`; anything in between is `stable`. Over the whole corpus
that splits the vocabulary into 1,571 hot, 864 stable and 1,181 faded &mdash; `large
language models` and `diffusion models` hot, `Transformer` and `reinforcement learning`
stable, `deep neural networks` and `gradient descent` faded.

Selecting a term shows the two shares the label was read off, next to its name:
`Transformer &mdash; 4,685 papers · stable (6.0% → 8.2%, ×1.37) · ubiquitous`. A term
with no papers in the early window has grown from nothing and gives `none → 1.2%`
instead of a ratio.

**Reach** asks whether all three conferences use the term, counted per year and only
over the years the term appears in at all &mdash; a term that is merely young is not
called niche for the years before it existed. It is `ubiquitous` when at least half of
those years have it at every venue, otherwise `niche`: 2,461 against 1,155 over the whole
corpus, and roughly the same 2:1 split inside each of the three trend classes, so the
two labels really do measure different things. `GRPO` and `Sparse Autoencoders` are
niche; `large language models` and `lower bound` are not.

Two counters read off the filters. Above the map, how many of the terms on it got a
name (`70 named of 3,616 matching terms`) &mdash; every matching term is drawn, but a
name is only written where one fits, so the number is tallied from what landed; in the
header, the terms themselves and the papers
behind them &mdash; `2,077 terms, used by 3,104 of the 3,106 papers in 1 area`, where the
middle number is the papers in the selection using at least one term the labels allow
(with every label on, the gap to the last number is the papers carrying no extracted
term at all).

Paper sets overlap and so cannot be added up: the page holds the papers behind every
term, so it marks them off instead. The area and subarea chips keep their plain paper
counts: they are the input you pick from, and a term's labels are only defined once a
selection exists.

Years the selection has no papers in are skipped, and reach ignores years where the
selection is missing a venue &mdash; without that, the missing early-year areas above
would make every term in a filtered view look hot and niche at once.

Both labels are read over the years **all three venues** have published &mdash; currently
all of 2021&ndash;2026. A share of a year only one venue has published (ICLR comes out
months before the other two) is not the same measurement as a share of a full year:
leaving it in the trend window would read every term of that venue's flavour as hot and
the rest as faded. Such a year's papers still count everywhere else &mdash; a term's
place on the map, the plot, the paper lists. A selection with no complete year behind
it at all, such as a subarea only one venue has used, has
nothing to compare and reads as `stable`. In the plot, a venue that has not published a
year is sent as `null` rather than `0`, so its line stops instead of diving to the axis.

## How terms are found

Candidates are 1&ndash;3 word n-grams from titles and abstracts, counted per paper: a
term appearing twenty times in one abstract still counts once. A candidate is accepted
as a professional term when it is frequent enough (20+ papers) and shows at least one
sign of being domain vocabulary rather than prose:

| signal | example |
| --- | --- |
| written in all caps | `SAE`, `RLHF`, `GNN` |
| title-cased mid-sentence | `Sparse Autoencoder`, `Vision Transformer` |
| expanded from a parenthesised acronym | `mixture of experts (MoE)` |
| words stick together far more than chance, **and** the phrase names a fair share of its own papers' titles | `gradient descent`, `in-context learning` |

That last pair of tests is what keeps out academic boilerplate. Cohesion alone is not
enough: `wide range` and `et al` stick together at least as tightly as any real term.
What separates them is titles &mdash; `in-context learning` names 33% of the titles of
the papers that use it and `gradient descent` 16%, while `wide range`, `shed light` and
`et al` name essentially none. Collocation strength is measured over token positions,
not documents; at document level a word like `learning` appears in half the corpus and
nothing looks surprising beside it.

Terms are then case- and plural-folded, and a short term is dropped when a longer one
covers nearly all of it (`language model` gives way to `large language model` only if
almost every mention is the longer phrase).

## The synonym list

`build` writes `synonyms.txt`, one row per term:

```
Sparse Autoencoder:
Vision Transformer:
```

As specified for this first round, every row holds a single term and nothing is
aggregated. Fill in variants after a colon and re-run `build` to merge them:

```
Sparse Autoencoder: SAE, sparse autoencoders
```

`build` never overwrites an edited `synonyms.txt` &mdash; delete the file to regenerate it.

`synonyms_suggested.txt` is written fresh each build and holds the acronym definitions
found in the abstracts (`Mixture of Experts: MoE`) as a starting point. It is not
applied automatically; move rows into `synonyms.txt` to use them.

Matching an acronym to its expansion allows a word to contribute more than its initial,
since ML compounds routinely do: `sparse autoencoder` &rarr; SAE, `variational
autoencoder` &rarr; VAE, `multilayer perceptron` &rarr; MLP.

## Layout

```
jargonome.py        fetch / build / serve
terms.py            term and acronym extraction
data/loaders.py     download and normalize paper metadata
data/cache/         raw per-conference-year metadata  (gitignored)
web/index.html      the site, filtering and all
web/data/           what build writes for it: the index and the paper files
.github/workflows/  publishes web/ to GitHub Pages
```

## The map

Every matching term is a dot: how big it is along the x axis, how far it moved along
the y. Both axes are logarithmic. Papers because the counts run from 20 to 11,700, three
decades that a linear axis would pile against the left edge; growth because a halving
and a doubling should sit the same distance from the middle. The y axis is the ratio
behind the `trend` label &mdash; the term's share of the last two years over its share
of the first two &mdash; so the 1.5&times; thresholds are the dashed lines that divide
hot from stable from faded, and a filter chip and a region of the plot say the same
thing.

Acronyms are drawn warm and words cool; a `ubiquitous` term is
filled in and a `niche` one left hollow, so reach reads off the dot without spending an
axis. Both numbers are already on the term after `recompute()`, so drawing the map is a
placement rather than a search, and nothing is dropped for want of room.

Two rows sit past the &times;10 rungs, fenced off by a dotted line: `new` for a term
whose first window is empty and `gone` for one whose last is, which have no ratio to
plot at all. 552 terms arrived from nothing over the whole corpus, so those rows are
spread over a band rather than stacked on one line, each term hashed to its own place
in it. A ratio beyond &times;10 is clamped onto the rung itself.

Names are written for the largest terms that have room for one. The dots come in
descending order of papers and a name is drawn only where its box misses every box
already written, so the map names the biggest terms it can fit &mdash; up to 70 &mdash;
and the rest answer to hover and to the search box. The selected term is named first,
so a term picked out of the search box is always shown, and its dot is drawn larger, in
magenta with a white ring &mdash; a hue far enough from both the acronym orange and the
word blue to be found at a glance. Clicking a dot and typing the term into the search
box do the same thing, so either way the map, the plot and the paper list point at one
term.

## Determinism

A fixed seed and sorted passes throughout: the same cache produces a byte-identical
index, and the map is deterministic by construction &mdash; every dot is placed by two
numbers off the term, and the edge rows are spread by a hash of the term rather than by
a random draw.

## License

The code is MIT-licensed &mdash; see `LICENSE`. `CITATION.cff` is there if you would
rather cite it than just copy it.

**The paper metadata is not covered by that license.** `fetch` downloads titles,
abstracts and author lists from the conference sites into `data/cache/`, which is
gitignored and never redistributed here; those records remain subject to the ICLR, ICML,
NeurIPS and OpenReview terms. The repo ships the fetcher, not the corpus.

`web/data/` is the exception to that, by necessity: a static site carries its data with
it, so publishing one means committing the titles, author lists and links it shows (the
abstracts stay out &mdash; only the mined terms survive them). Building in CI instead of
committing `web/data/` is the alternative if that is not wanted.

`synonyms.txt` is checked in and holds terms mined from the abstracts. Isolated
one-to-three word phrases carry no copyright of their own &mdash; whole abstracts do, so
they stay out of the repo.
