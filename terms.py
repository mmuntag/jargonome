"""Extract 1-3 word technical terms and acronyms from paper titles and abstracts.

A candidate n-gram is accepted as a *professional term* if it is frequent enough and
shows at least one sign of being domain vocabulary rather than prose:

  * it is an acronym (all-caps token, e.g. ``SAE``);
  * it is written in title case mid-sentence (``Sparse Autoencoder``, ``Vision Transformer``);
  * it is the expansion of a parenthesised acronym somewhere in the corpus;
  * for multi-word terms, its parts stick together far more than chance (NPMI)
    *and* it is named in a fair share of its papers' titles.  That last test is
    what separates real vocabulary from cohesive academic prose: "gradient
    descent" heads 16% of its titles and "in-context learning" 36%, while "wide
    range", "shed light" and "et al" head essentially none.

Counting is document-level: a term is counted once per paper, no matter how often it
occurs there.  Everything is derived from sorted, deterministic passes over the corpus.
"""

import math
import re
from collections import Counter, defaultdict

MIN_DF = 20  # a term must appear in at least this many papers
CAP_RATIO = 0.15  # share of papers where a phrase is title-cased mid-sentence
CAP_RATIO_1 = 0.30  # stricter for single words: they inherit capitals from compounds
ACR_RATIO = 0.5  # share of occurrences that must be all-caps to count as an acronym
NPMI_MIN = 0.30  # cohesion floor for multi-word terms
TITLE_RATE = 0.10  # ...and it must carry this share of its papers' titles
TITLE_MIN = 3  # with an absolute floor, so rare phrases are not admitted on noise
NEST_RATIO = 0.8  # drop a short term if a longer one covers this much of it
MAX_N = 3

# A token must contain a letter but may start with a digit, so "3D" stays whole.
WORD = re.compile(r"[A-Za-z0-9]*[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*")
CLAUSE = re.compile(r"[^A-Za-z0-9\-' ]+")
ACRONYM = re.compile(r"^([A-Z][A-Z0-9]{1,7})s?$")
# "sparse autoencoders (SAEs)" -> expansion, acronym
EXPANSION = re.compile(
    r"((?:[A-Za-z][A-Za-z0-9-]*\s+){0,2}[A-Za-z][A-Za-z0-9-]*)\s*\(([A-Z][A-Za-z0-9-]{1,7})s?\)"
)
MIN_ACR_LETTERS = 2  # "(A-shift)" is not an acronym definition

# Function words only.  Content words are filtered by capitalisation and cohesion,
# never by a hand-written list, so "Language Model" or "Diffusion Model" survive.
STOP = set(
    """a an the and or but if then else of in on at to for with by from as into onto within
    is are was were be been being am do does did done has have had having can could may might
    must shall should will would we our us you your they their them it its he she his her
    this that these those which who whom whose what when where while how why not no nor so
    such than then there here also however therefore thus hence moreover furthermore both
    all any each either neither more most less least much many few some other others same
    very only just even still yet about between among against during over under above below
    through across per via without within upon out up down off again further once because
    since although though whether i ii iii iv""".split()
)
# Function words allowed *inside* a phrase: "mixture of experts", "bag of words".
GLUE = {"of", "for", "in", "on", "with", "and", "to", "the", "a", "an"}
NOT_ACRONYMS = {"I", "A", "II", "III", "IV", "V", "VI", "OK", "US", "UK", "EU"}


def _singular(w):
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    # Strip a plural "s" only after a consonant: keeps "bias", "analysis", "loss".
    if len(w) > 3 and w.endswith("s") and w[-2] not in "aeious":
        return w[:-1]
    return w


def _key(tokens):
    """Case- and plural-normalised lookup key for a phrase."""
    low = [t.lower() for t in tokens]
    return " ".join(low[:-1] + [_singular(low[-1])])


def normalize(phrase):
    """Public lookup key for a phrase, used when reading the synonym file."""
    return _key(phrase.split())


def _clauses(text):
    """Tokenised clauses; splitting on punctuation stops phrases crossing boundaries."""
    return [WORD.findall(c) for c in CLAUSE.split(text)]


def _is_acronym(tok):
    m = ACRONYM.match(tok)
    return bool(m) and m.group(1) not in NOT_ACRONYMS


def _shaped(tokens):
    """Could this token run be a term at all? Edges must carry content."""
    if tokens[0].lower() in STOP or tokens[-1].lower() in STOP:
        return False
    return all(t.lower() not in STOP or t.lower() in GLUE for t in tokens[1:-1])


def _titlecased(tokens, first_in_clause):
    """Title-cased mid-sentence: the signal that authors treat this as a proper term."""
    if first_in_clause:
        return False  # sentence-initial capitals say nothing
    content = [t for t in tokens if t.lower() not in GLUE]
    return all(t[0].isupper() for t in content)


def _ngrams(paper, n, allowed=None):
    """{key: (occurrences, title-cased anywhere, seen in the title)} for one paper.

    ``allowed`` is the set of frequent single-word keys.  A phrase is never more
    frequent than its rarest word, so pruning on words loses nothing and keeps the
    n-gram space small.  Capitalisation is judged on the abstract alone -- titles
    are title-cased throughout and would say nothing.
    """
    found = {}
    for text, is_title in ((paper["title"], True), (paper["abstract"], False)):
        for tokens in _clauses(text):
            for i in range(len(tokens) - n + 1):
                gram = tokens[i : i + n]
                if not _shaped(gram):
                    continue
                # Glue words are never counted alone, so they are exempt.
                if allowed is not None and any(
                    _key([t]) not in allowed
                    for t in gram
                    if t.lower() not in GLUE
                ):
                    continue
                key = _key(gram)
                cap = not is_title and _titlecased(gram, i == 0)
                seen, was_cap, was_title = found.get(key, (0, False, False))
                found[key] = (seen + 1, was_cap or cap, was_title or is_title)
    return found


def _count(papers, n, allowed=None):
    """Per n-gram: document, token, title-case and in-title frequency.

    ``df`` counts papers (what the site reports); ``tf`` counts occurrences and is
    used only for collocation strength, which is meaningless at document level --
    "learning" appears in half the papers, so nothing looks surprising next to it.
    """
    df, tf, cap, tdf = Counter(), Counter(), Counter(), Counter()
    for p in papers:
        for key, (seen, is_cap, in_title) in _ngrams(p, n, allowed).items():
            df[key] += 1
            tf[key] += seen
            if is_cap:
                cap[key] += 1
            if in_title:
                tdf[key] += 1
    return df, tf, cap, tdf


def _abbreviates(words, letters):
    """Could these words be abbreviated to these letters?

    Each word must supply its own initial and may supply further letters from
    inside itself, in order -- which is how "sparse autoencoder" yields SAE and
    "variational autoencoder" yields VAE.  Splits are tried exhaustively; with at
    most three words the search is trivial.
    """
    if not words:
        return not letters
    word = words[0].lower()
    if not letters or word[0] != letters[0].lower():
        return False
    taken, pos = 1, 1
    while True:
        if _abbreviates(words[1:], letters[taken:]):
            return True
        if taken >= len(letters):
            return False
        found = word.find(letters[taken].lower(), pos)
        if found < 0:
            return False
        taken, pos = taken + 1, found + 1


def _expansions(papers):
    """Acronyms defined in the text: {expansion key: {acronyms}}."""
    pairs = defaultdict(set)
    for p in papers:
        for expansion, acr in EXPANSION.findall(p["abstract"]):
            letters = [c for c in acr if c.isupper()]
            if len(letters) < MIN_ACR_LETTERS:
                continue
            # Prefer the longest expansion the acronym can be read from.  Never a
            # single word: with a word free to supply several letters, almost any
            # acronym can be read out of one ("optimization" would spell OT).
            for n in range(MAX_N, 1, -1):
                words = expansion.split()[-n:]
                if len(words) == n and _abbreviates(words, letters):
                    pairs[_key(words)].add(acr)
                    break
    return pairs


def _npmi(key, tf, tf1, tokens):
    """How much more than chance the words of a phrase occur side by side.

    Probabilities are over token positions.  Glue words carry no count of their
    own and are skipped, which is what we want: "mixture of experts" should be
    judged on "mixture" and "experts".
    """
    p = tf[key] / tokens
    joint = sum(math.log(tf1[w] / tokens) for w in key.split() if tf1.get(w))
    if not joint or p <= 0:
        return 0.0
    return (math.log(p) - joint) / -math.log(p)


def _acronym_df(papers):
    """Papers per key where the word is written all-caps.

    Keys are case-folded, so "LEARNING" shouted in one abstract collides with the
    ordinary word.  Only a key that is *usually* all-caps is really an acronym.
    """
    seen = Counter()
    for p in papers:
        hits = {
            _key([t])
            for tokens in _clauses(p["abstract"])
            for t in tokens
            if _is_acronym(t)
        }
        seen.update(hits)
    return seen


def _select(df, tf, cap, tdf, tf1, tokens, expansions, acronyms):
    """Accept the n-grams that look like domain vocabulary."""
    keep = []
    for key, n in df.items():
        if n < MIN_DF:
            continue
        words = key.split()
        # A hyphenated word ("chain-of-thought") is a phrase in disguise, so it is
        # held to the phrase bar rather than the stricter single-word one.
        compound = len(words) > 1 or "-" in key
        floor = CAP_RATIO if compound else CAP_RATIO_1
        named = key in acronyms or key in expansions or cap[key] / n >= floor
        cohesive = (
            len(words) > 1
            and tdf[key] >= TITLE_MIN
            and tdf[key] / n >= TITLE_RATE
            and _npmi(key, tf, tf1, tokens) >= NPMI_MIN
        )
        if named or cohesive:
            keep.append(key)
    return keep


def _drop_nested(keys, df):
    """Drop "language model" when almost all of it is "large language model"."""
    # Longest first, then alphabetical: a total order, so the result never depends
    # on how the counters happened to be filled.
    by_len = sorted(keys, key=lambda k: (-len(k.split()), k))
    out = []
    for key in by_len:
        padded = f" {key} "
        if any(
            padded in f" {longer} " and df[longer] >= NEST_RATIO * df[key]
            for longer in out
        ):
            continue
        out.append(key)
    return out


def extract(papers):
    """Return (terms, expansions).

    ``terms`` is a list of ``{key, term, df, acronym}`` sorted by document frequency;
    ``term`` is the most common surface form seen in the corpus.
    """
    df1, tf1, cap1, tdf1 = _count(papers, 1)
    frequent = {k for k, v in df1.items() if v >= MIN_DF}
    df2, tf2, cap2, tdf2 = _count(papers, 2, frequent)
    df3, tf3, cap3, tdf3 = _count(papers, 3, frequent)
    tokens = sum(tf1.values())

    df = Counter(df1) + Counter(df2) + Counter(df3)
    tf = Counter(tf1) + Counter(tf2) + Counter(tf3)
    cap = Counter(cap1) + Counter(cap2) + Counter(cap3)
    tdf = Counter(tdf1) + Counter(tdf2) + Counter(tdf3)
    expansions = _expansions(papers)

    acr_df = _acronym_df(papers)
    acronyms = {
        k
        for k, n in acr_df.items()
        if n >= MIN_DF and n >= ACR_RATIO * df1.get(k, 0)
    }

    keys = _select(df, tf, cap, tdf, tf1, tokens, expansions, acronyms)
    keys = _drop_nested(keys, df)

    surface = _surface_forms(papers, set(keys))
    terms = [
        {
            "key": k,
            "term": surface.get(k, k),
            "df": df[k],
            "acronym": k in acronyms and len(k.split()) == 1,
        }
        for k in keys
    ]
    terms.sort(key=lambda t: (-t["df"], t["key"]))
    return terms, expansions


def _surface_forms(papers, keys):
    """The most frequent original spelling of each term, for display."""
    seen = defaultdict(Counter)
    for p in papers:
        for text in (p["title"], p["abstract"]):
            for tokens in _clauses(text):
                for n in range(1, MAX_N + 1):
                    for i in range(len(tokens) - n + 1):
                        gram = tokens[i : i + n]
                        key = _key(gram)
                        if key in keys:
                            seen[key][" ".join(gram)] += 1
    # Ties break on the spelling itself so runs are reproducible.
    return {
        k: min(c.most_common(), key=lambda kv: (-kv[1], kv[0]))[0]
        for k, c in seen.items()
    }


def occurrences(papers, keys):
    """{term key: [paper index]} -- which papers each accepted term appears in."""
    keys = set(keys)
    postings = defaultdict(list)
    for i, p in enumerate(papers):
        hits = set()
        for n in range(1, MAX_N + 1):
            hits |= {k for k in _ngrams(p, n) if k in keys}
        for k in sorted(hits):
            postings[k].append(i)
    return postings
