# mlconcepts

Which ideas the machine learning community actually talked about, 2021&ndash;2025.

`mlconcepts` downloads every accepted paper from ICLR, ICML and NeurIPS across those
five years, mines the technical vocabulary out of the titles and abstracts, and serves
a small site for exploring how each term rose or fell.

- pick one or more **primary areas** &mdash; everything below is built from those papers;
- narrow the vocabulary by **trend** (hot / stable / faded) and **reach** (ubiquitous / niche);
- a **word cloud** of the 750 largest terms and acronyms, sized by how many papers use
  each one, over a count of how many of the matching terms it actually drew;
- click a term for a **line plot** of papers per year, one line per conference;
- click a point for the **papers** behind it, with authors and links.

## Requirements

Python &ge; 3.10. Nothing else &mdash; the pipeline and the server use only the standard
library, and the two front-end libraries (wordcloud2.js, Chart.js) come from a CDN.

## Install

```sh
git clone <this repo> && cd mlconcepts
uv venv && source .venv/bin/activate
```

There are no packages to install; `requirements.txt` is empty by design.

## Usage

```sh
python mlconcepts.py fetch    # download paper metadata  (~65 MB, a few minutes)
python mlconcepts.py build    # extract terms and index  (~2 minutes)
python mlconcepts.py serve    # http://localhost:8000
```

`fetch` skips conference-years it already has; `--force` re-downloads them. `serve`
takes `--port`.

## Where the data comes from

Each venue publishes its accepted papers as one JSON file per year on its own site:

```
https://{conf}.cc/static/virtual/data/{conf}-{year}-orals-posters.json
```

One schema covers all 15 conference-years, with titles, abstracts, author lists and a
link per paper (the OpenReview forum where the venue provides one, otherwise the
paper's page on the conference site).

Every oral is listed a second time as a poster, so about 8% of the raw rows are the
same paper twice; `load()` keeps one row per title per conference-year. The corpus is
**39,186 papers** from 42,801 raw rows.

## Primary areas

The venues tag each paper with a subject as `Area->Subarea` (NeurIPS 2023 uses `/`),
and the filter groups papers by the top-level area. Nothing appears until at least one
area is chosen; `All` selects every area, which is the same as no filter at all. Term
counts, the trend and reach labels, the plot and the paper list are all recomputed over
the selection, so the panels always describe the same set of papers.

Two wrinkles in the published data are smoothed over in `data/loaders.py`:

- **NeurIPS 2024 published the subarea alone**, so its vision papers say
  `Computer Vision` where every other year says `Applications->Computer Vision`. Its
  labels are folded back onto the taxonomy the other fourteen conference-years share;
  without that, `Applications` would show a hole in 2024.
- **`Miscellaneous Aspects of Machine Learning` was renamed** `General Machine Learning`
  in 2025; the two are merged.

**The areas only go back so far.** ICLR, ICML and NeurIPS published no area at all for
2021 and 2022, and neither ICLR nor ICML did for 2023 &mdash; 15,065 papers, 38% of the
corpus. Those sit in a selectable `Unspecified` area. So any filtered plot reads zero
for the early years, which is missing metadata rather than a real absence; the page says
so above the filter. Filter on `All` (or include `Unspecified`) for a trend line that
covers all five years.

## Trend and reach

Every term carries one label from each of two groups, so the groups partition the
vocabulary and "all on" is the same as no filter: clicking a label keeps only its
terms, clicking it again drops the filter, and a group is never left empty. Each
label's count is taken under the other group's filter, so the counts in a row always
add up to the terms currently in the cloud's pool. Both labels are read off the term's
paper counts per conference and year &mdash; `trend()` and `reach()` in `mlconcepts.py` are
the whole definition &mdash; and both are recomputed over the chosen areas, like the
counts themselves.

**Trend** compares the term's *share* of the papers in the first two years against the
last two. Shares, not counts: the three conferences grew from 4.4k papers in 2021 to
13k in 2025, so raw counts rise for nearly every term. A move of 1.5&times; either way
makes a term `hot` or `faded`; anything in between is `stable`. Over the whole corpus
that splits the vocabulary into roughly equal thirds &mdash; `LLMs` and `diffusion
models` hot, `Transformer` and `reinforcement learning` stable, `deep neural networks`
and `gradient descent` faded.

**Reach** asks whether all three conferences use the term, counted per year and only
over the years the term appears in at all &mdash; a term that is merely young is not
called niche for the years before it existed. It is `ubiquitous` when at least half of
those years have it at every venue, otherwise `niche`: 1,796 against 814 over the whole
corpus, and roughly the same 2:1 split inside each of the three trend classes, so the
two labels really do measure different things. `Waymo Open Dataset` and `Text-to-SQL`
are niche; `LLMs` and `lower bound` are not.

Two counters read off the filters. Above the cloud, how many of the matching terms it
drew (`750 of 2,610`) &mdash; the layout is asked for the 750 largest and skips
anything it cannot place, so the number is tallied from what landed, not from what was
asked for; in the header, the terms themselves and the papers
behind them &mdash; `682 terms, used by 1,124 of the 2,031 papers in 1 area`, where the
middle number is the papers in the selection using at least one term the labels allow
(with every label on, the gap to the last number is the papers carrying no extracted
term at all).

Paper sets overlap and so cannot be added up, so each paper is sent as a six-bit mask
of the label pairs its own terms carry, and the page sums the masks that overlap the
selection. The area chips keep their plain per-area paper counts: they are the input
you pick from, and a term's labels are only defined once a selection exists.

Years the selection has no papers in are skipped, and reach ignores years where the
selection is missing a venue &mdash; without that, the missing early-year areas above
would make every term in a filtered view look hot and niche at once.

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
What separates them is titles &mdash; `in-context learning` names 36% of the titles of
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
mlconcepts.py       fetch / build / serve
terms.py            term and acronym extraction
data/loaders.py     download and normalize paper metadata
data/cache/         raw per-conference-year metadata   (gitignored)
data/index/         terms and papers used by the site  (gitignored)
web/index.html      the site
```

## The word cloud

The cloud asks for the 750 largest matching terms. Font size goes with the square root
of the paper count, so the *area* a term covers &mdash; what the eye actually compares
&mdash; is proportional to that count. The constant is solved for rather than fixed:
the words' total area is set to fill 80% of the canvas, so a filter that leaves only
small terms still fills the picture instead of drawing them so large that most would
not fit. A 10px floor keeps the smallest ones readable.

## Determinism

A fixed seed and sorted passes throughout: the same cache produces a byte-identical
index, and the word cloud lays out identically on every run because the page seeds its
own PRNG before drawing.

## License

The code is MIT-licensed &mdash; see `LICENSE`. `CITATION.cff` is there if you would
rather cite it than just copy it.

**The paper metadata is not covered by that license.** `fetch` downloads titles,
abstracts and author lists from the conference sites into `data/cache/`, which is
gitignored and never redistributed here; those records remain subject to the ICLR, ICML,
NeurIPS and OpenReview terms. The repo ships the fetcher, not the corpus.

`synonyms.txt` is checked in and holds terms mined from the abstracts. Isolated
one-to-three word phrases carry no copyright of their own &mdash; whole abstracts do, so
they stay out of the repo.
