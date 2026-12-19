"""
Retrieval over the course, for the tutor and the learning path.

The tutor used to answer from the circuit on screen and the model's general
knowledge, and nothing else: a learner asking why |+⟩ and |−⟩ give the same
histogram got an answer that might or might not match what lesson 2 told
them, and was never pointed back at it. Every answer now starts by finding the
passages of this course that bear on the question, and the model is asked to
ground its answer in them and cite them; the learning path uses the same
index to turn "your weakest skill is measurement" into the lessons that teach
it.

The corpus is the course itself — 53 lessons, their checkpoints, the six labs
and the algorithm walkthroughs — exported from the site's own TypeScript by
`npm run corpus` into app/data/course_corpus.json, so what the tutor cites is
word for word what the learner read.

Retrieval is BM25 over sparse term vectors, in pure Python. That is a choice,
not a placeholder: the corpus is 142 passages written in one consistent
vocabulary, and a neural embedding model would cost a download and a few
hundred megabytes of RAM on a host that already sits close to its limit with
Qiskit, Cirq and PennyLane loaded — to beat keyword matching on text whose
keywords are this distinctive. What a general-purpose tokenizer gets wrong
about this subject is handled explicitly instead: kets become tokens (|+⟩ is
not punctuation), an upper-case H or X is a gate rather than a stray letter,
and the field's synonyms — CX and CNOT, Hadamard and H, QFT and Fourier — are
folded together before anything is counted.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.core.curriculum import MODULE_BY_SLUG

CORPUS_PATH = Path(__file__).resolve().parent.parent / "data" / "course_corpus.json"

# BM25's usual constants. b below the textbook 0.75 because a long lesson here
# is long because it says more, not because it repeats itself.
K1 = 1.2
B = 0.6

#: How much a passage's title and summary count, relative to its body.
TITLE_WEIGHT = 3
SUMMARY_WEIGHT = 2

#: Weight of a related term added to a query, relative to the terms typed.
RELATED_WEIGHT = 0.35

#: A passage scoring below this share of the best one is not worth showing.
RELATIVE_FLOOR = 0.4
#: Nor is anything below this, however good it is relative to the rest: a
#: greeting matches nothing well, and the best of nothing is still nothing.
ABSOLUTE_FLOOR = 3.5


@dataclass(frozen=True)
class Passage:
    id: str
    kind: str  # lesson | checkpoint | lab | algorithm
    title: str
    summary: str
    text: str
    url: str
    module: str | None = None
    lesson: int | None = None
    algorithm: str | None = None
    heading: str | None = None

    @property
    def source(self) -> str:
        """Where the passage lives, as the site names it."""
        if self.module and self.module in MODULE_BY_SLUG:
            return MODULE_BY_SLUG[self.module].title
        return self.heading or "QuantaVerse"

    @property
    def place(self) -> str:
        """`Measurement & Probability, lesson 2` — what a learner would look for."""
        if self.kind in {"lesson", "checkpoint"} and self.lesson is not None:
            return f"{self.source}, lesson {self.lesson + 1}"
        return self.source


@dataclass(frozen=True)
class Hit:
    passage: Passage
    score: float


KIND_WEIGHT = {"lesson": 1.0, "lab": 0.95, "algorithm": 0.85, "checkpoint": 0.8}


# --- text to terms ------------------------------------------------------------

STOPWORDS = frozenset(
    """
    a about above after again against all also am an and any are as at be because been
    before being below between both but by can could did do does doing down during each
    even every few for from further get gets got had has have having he her here hers him
    his how i if in into is it its itself just let lets like ll made make makes many may
    me might more most much must my no nor not now of off on once one only or other our
    out over own per really same say says see seem she should so some still such take than
    that the their them then there these they thing things this those though through to
    too two under until up us use used uses using very via want was way we well were what
    when where whether which while who whom why will with without would yet you your
    yours ve re don doesn didn isn wasn aren won also tell explain mean means please
    """.split()
)

# Folded together before counting, on both sides, so either spelling finds the
# other. Order matters: the longer phrases go first.
PHRASES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.IGNORECASE), replacement)
    for pattern, replacement in (
        (r"controlled[\s-]*not|\bc-?not\b|\bcx\b", " cnot "),
        (r"controlled[\s-]*z\b|\bcz\b", " cz "),
        (r"\bccx\b|\btoffoli\b", " toffoli "),
        (r"quantum\s+fourier\s+transform|\bqft\b", " qft fourier "),
        (r"\bhadamards?\b", " qvgh "),
        (r"pauli[\s-]*x\b|\bnot\s+gate\b|bit[\s-]*flip", " qvgx "),
        (r"pauli[\s-]*y\b", " qvgy "),
        (r"pauli[\s-]*z\b|phase[\s-]*flip", " qvgz "),
        (r"\b([hxyzst])[\s-]*gates?\b", r" qvg\1 "),
        (r"deutsch\s*[–—-]\s*jozsa|deutsch\s+jozsa|\bdj\b", " deutschjozsa "),
        (r"bernstein\s*[–—-]\s*vazirani|bernstein\s+vazirani", " bernsteinvazirani "),
        (r"\bgrover'?s\b", " grover "),
        (r"\bshor'?s\b", " shor "),
        (r"phase[\s-]*kick[\s-]*back", " phasekickback "),
        (r"\bbell\s+(?:pairs?|states?)\b", " bellpair "),
        (r"\bepr\s+pairs?\b", " bellpair "),
        (r"\bbloch\s+spheres?\b", " bloch "),
    )
)

# Kets are content. |+⟩ and |−⟩ are the two most important states in the first
# module, and a tokenizer that drops punctuation reduces both to nothing.
KET = re.compile(r"\|\s*([^|⟩>\s]{1,8})\s*[⟩>]")
KET_SPELLING = {"+": "plus", "-": "minus", "−": "minus", "ψ": "psi", "φ": "phi"}

# An upper-case gate letter standing on its own: "an H on q0", "X then CNOT".
# Lower case is left alone, because x and y in this course are just as often
# function inputs and coordinates.
GATE_LETTER = re.compile(r"(?<![A-Za-z0-9|])([HXYZST])(?![A-Za-z0-9'⟩])")

WORD = re.compile(r"[a-z0-9]+")

# Longest first. Enough of a stemmer to put a family of words on one term —
# measure, measured, measuring, measurement; diffuser, diffusion; correlated,
# correlation — without pulling in a library for it.
SUFFIXES = tuple(
    sorted(
        (
            "ifications", "ification", "ifiers", "ifier", "ified", "ifies", "ify",
            "ations", "ation", "ements", "ement", "ments", "ment", "ities", "ity",
            "ically", "ical", "ences", "ence", "ances", "ance", "ness", "ings", "ing",
            "ions", "ion", "ers", "er", "edly", "ed", "ies", "es", "ly", "s", "e",
        ),
        key=len,
        reverse=True,
    )
)

# Terms that usually mean the same lesson is wanted, added to a query at a
# fraction of the weight of what was typed. Written as plain words and put
# through the same pipeline as everything else, so the two cannot disagree
# about how a word is spelled once stemmed.
RELATED_WORDS: dict[str, str] = {
    "entanglement": "Bell pair, CNOT, correlation",
    "Bell pair": "entanglement, CNOT",
    "superposition": "Hadamard, |+⟩, amplitude",
    "measurement": "Born rule, probability, collapse, shots",
    "collapse": "measurement",
    "histogram": "shots, probability, measurement",
    "probability": "amplitude, Born rule",
    "interference": "amplitude, cancel",
    "phase": "Z gate, S gate, T gate, relative",
    "oracle": "phase kickback, query",
    "phase kickback": "oracle, |−⟩",
    "Grover": "amplification, diffuser, oracle",
    "diffuser": "Grover, amplification",
    "Shor": "period, QFT, factoring",
    "QFT": "period",
    "transpiler": "Qiskit",
    "Bloch sphere": "rotation",
    "speedup": "classical, query",
}


def _stem(word: str) -> str:
    # The gate and ket tokens this module makes are spelled exactly.
    if word.startswith("qv") or word.isdigit():
        return word
    for _ in range(2):
        for suffix in SUFFIXES:
            if word.endswith(suffix) and len(word) - len(suffix) >= 4:
                word = word[: -len(suffix)]
                break
        else:
            break
    # correlat(ed) and correl(ation) are the same word.
    if word.endswith("at") and len(word) > 6:
        word = word[:-2]
    return word


def _ket(match: re.Match[str]) -> str:
    inner = "".join(KET_SPELLING.get(char, char) for char in match.group(1).lower())
    inner = re.sub(r"[^a-z0-9]", "", inner)
    return f" qvk{inner} " if inner else " "


def terms(text: str) -> list[str]:
    """Text as the index sees it: folded, stemmed, stopwords out."""
    text = unicodedata.normalize("NFC", text)
    text = KET.sub(_ket, text)
    text = GATE_LETTER.sub(lambda match: f" qvg{match.group(1).lower()} ", text)
    for pattern, replacement in PHRASES:
        text = pattern.sub(replacement, text)
    out: list[str] = []
    for word in WORD.findall(text.lower()):
        if word in STOPWORDS or (len(word) < 2 and not word.isdigit()):
            continue
        out.append(_stem(word))
    return out


def _features(words: list[str]) -> list[str]:
    """Words and the pairs they make: "relative phase", "shot noise"."""
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]


def _bag(passage: Passage) -> Counter[str]:
    """A passage's terms, with its title and summary counted more than its body."""
    bag: Counter[str] = Counter()
    for _ in range(TITLE_WEIGHT):
        bag.update(_features(terms(passage.title)))
    for _ in range(SUMMARY_WEIGHT):
        bag.update(_features(terms(passage.summary)))
    bag.update(_features(terms(passage.text)))
    return bag


@lru_cache(maxsize=1)
def _related() -> dict[str, tuple[str, ...]]:
    table: dict[str, tuple[str, ...]] = {}
    for word, others in RELATED_WORDS.items():
        extra = tuple(term for term in terms(others) if term)
        for key in terms(word):
            table[key] = tuple(dict.fromkeys(table.get(key, ()) + extra))
    return table


# --- the index ----------------------------------------------------------------


class CourseIndex:
    """BM25 over sparse term vectors, built once per process."""

    def __init__(self, passages: list[Passage]) -> None:
        self.passages = passages
        documents = [_bag(passage) for passage in passages]

        self.count = len(documents) or 1
        frequency: Counter[str] = Counter()
        for bag in documents:
            frequency.update(bag.keys())
        self.idf = {
            term: math.log(1 + (self.count - df + 0.5) / (df + 0.5))
            for term, df in frequency.items()
        }
        self.average = sum(sum(bag.values()) for bag in documents) / self.count or 1.0

        # Each passage as a sparse vector of BM25 weights, so a query is a dot
        # product against it rather than a recount.
        self.vectors = [self._vector(bag) for bag in documents]

    def _vector(self, bag: Counter[str]) -> dict[str, float]:
        # A term the course never uses is as rare as a term can be.
        rarest = math.log(1 + (self.count + 0.5) / 0.5)
        norm = K1 * (1 - B + B * sum(bag.values()) / self.average)
        return {
            term: self.idf.get(term, rarest) * tf * (K1 + 1) / (tf + norm)
            for term, tf in bag.items()
        }

    def query_vector(self, query: str) -> dict[str, float]:
        words = terms(query)
        weights: dict[str, float] = {}
        for feature in _features(words):
            if feature in self.idf:
                weights[feature] = weights.get(feature, 0.0) + 1.0
        related = _related()
        for word in words:
            for extra in related.get(word, ()):
                if extra in self.idf and extra not in weights:
                    weights[extra] = RELATED_WEIGHT
        return weights

    def search(
        self,
        query: str,
        *,
        k: int = 4,
        kinds: set[str] | frozenset[str] | None = None,
        modules: set[str] | None = None,
        prefer_module: str | None = None,
        prefer_algorithm: str | None = None,
        exclude: set[str] | None = None,
        floor: bool = True,
        extra: list[Passage] | None = None,
    ) -> list[Hit]:
        """
        The passages that best answer `query`, best first.

        `prefer_*` is the page the learner is on: a passage from it gets a
        modest lift, enough to break a near tie in its favour and not enough to
        outrank a clearly better answer from elsewhere. `modules` restricts the
        search outright. A lesson and its own checkpoint count as one place, so
        the same lesson never fills two of the `k` slots.

        `extra` is material only this learner can see — their professor's own
        modules — scored on the course's statistics so it ranks against the
        course fairly, and never added to the shared index.
        """
        vector = self.query_vector(query)
        if not vector:
            return []

        passages = self.passages + list(extra or [])
        vectors = self.vectors + [self._vector(_bag(passage)) for passage in extra or []]
        scored: list[tuple[float, int]] = []
        for index, (passage, weights) in enumerate(zip(passages, vectors)):
            if kinds is not None and passage.kind not in kinds:
                continue
            if modules is not None and passage.module not in modules:
                continue
            if exclude and passage.id in exclude:
                continue
            score = sum(weight * weights.get(term, 0.0) for term, weight in vector.items())
            if score <= 0:
                continue
            if prefer_module and passage.module == prefer_module:
                score *= 1.3
            if prefer_algorithm and passage.algorithm == prefer_algorithm:
                score *= 1.3
            # The lessons teach; a checkpoint restates its lesson, and a
            # walkthrough applies ideas a lesson introduced. Both are worth
            # finding, and neither should outrank the lesson that says it first.
            score *= KIND_WEIGHT.get(passage.kind, 1.0)
            scored.append((score, index))

        scored.sort(reverse=True)
        if not scored:
            return []
        best = scored[0][0]
        if floor and best < ABSOLUTE_FLOOR:
            return []

        hits: list[Hit] = []
        places: set[tuple[str | None, int | None, str | None]] = set()
        for score, index in scored:
            if floor and score < best * RELATIVE_FLOOR:
                break
            passage = passages[index]
            place = (passage.module, passage.lesson, passage.algorithm if passage.lesson is None else None)
            if passage.kind in {"lesson", "checkpoint"} and place in places:
                continue
            places.add(place)
            hits.append(Hit(passage=passage, score=round(score, 3)))
            if len(hits) >= k:
                break
        return hits

    def lesson(self, module: str, index: int) -> Passage | None:
        for passage in self.passages:
            if passage.kind == "lesson" and passage.module == module and passage.lesson == index:
                return passage
        return None

    def lab(self, module: str) -> Passage | None:
        for passage in self.passages:
            if passage.kind == "lab" and passage.module == module:
                return passage
        return None


def load_passages(path: Path = CORPUS_PATH) -> list[Passage]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [
        Passage(
            id=item["id"],
            kind=item["kind"],
            title=item["title"],
            summary=item.get("summary") or "",
            text=item.get("text") or "",
            url=item.get("url") or "/",
            module=item.get("module"),
            lesson=item.get("lesson"),
            algorithm=item.get("algorithm"),
            heading=item.get("heading"),
        )
        for item in raw.get("passages", [])
    ]


@lru_cache(maxsize=1)
def course_index() -> CourseIndex:
    """The index, built on first use. An empty one if the corpus is missing."""
    try:
        return CourseIndex(load_passages())
    except (OSError, ValueError, KeyError):
        return CourseIndex([])


def search(query: str, **options: object) -> list[Hit]:
    return course_index().search(query, **options)  # type: ignore[arg-type]


def page_context(page: str | None) -> tuple[str | None, str | None]:
    """The module or algorithm a site path is about, if any."""
    if not page:
        return None, None
    parts = [part for part in page.split("?")[0].split("#")[0].split("/") if part]
    # A professor's own module: /curriculum/own/<slug>, /sandbox/own/<slug>.
    if len(parts) >= 3 and parts[0] in {"curriculum", "sandbox"} and parts[1] == "own":
        return parts[2], None
    if len(parts) >= 2 and parts[0] in {"curriculum", "sandbox"} and parts[1] in MODULE_BY_SLUG:
        return parts[1], None
    if len(parts) >= 2 and parts[0] == "algorithms":
        return None, parts[1]
    return None, None


def excerpt(passage: Passage, limit: int = 900) -> str:
    """The passage, cut at a sentence boundary near `limit` characters."""
    text = passage.text
    if len(text) <= limit:
        return text
    cut = text[:limit]
    stop = max(cut.rfind(". "), cut.rfind(".\n"))
    return (cut[: stop + 1] if stop > limit * 0.5 else cut.rstrip()) + " …"


def source_card(number: int, passage: Passage) -> dict[str, object]:
    """What the site shows under an answer, for one cited passage."""
    return {
        "n": number,
        "id": passage.id,
        "kind": passage.kind,
        "title": passage.title,
        "place": passage.place,
        "url": passage.url,
    }
