"""Grounded or not: verdict each claim in an AI answer against a reference.

Design rules (the whole point of the exercise):
- Three verdicts only: supported, contradicted, unsupported.
- A claim is judged against the reference document only, never against
  world knowledge. A true-but-absent claim is ``unsupported``.
- ``supported`` and ``contradicted`` must quote an exact evidence span
  from the reference. ``unsupported`` has empty evidence on purpose:
  the reference is silent, and that silence is the finding.
- Near-miss numbers ("45 days" vs "30 days") and flipped negations
  ("included" vs "not included") are ``contradicted``, not close enough.

The judge is deterministic and dependency-free (standard library only),
so every verdict can be explained and reproduced in tests. Retrieval is
token-overlap over reference sentences; judgement checks, in order:
antonym flips, negation flips, number/unit mismatches, then coverage.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

VERDICTS = ("supported", "contradicted", "unsupported")

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "it", "its", "this", "that", "these", "those", "there", "here",
    "of", "in", "on", "at", "to", "for", "with", "by", "from", "as",
    "and", "or", "but", "if", "then", "than", "so", "such", "into",
    "within", "per", "each", "all", "any", "you", "your", "we", "our",
    "they", "their", "he", "she", "his", "her", "i", "me", "my",
    "can", "could", "will", "would", "may", "might", "should", "do",
    "does", "did", "have", "has", "had", "get", "gets", "go", "goes",
    "also", "just", "very", "more", "most", "other", "about", "over",
    "after", "before", "when", "while", "who", "what", "which",
}

NEGATIONS = {"not", "no", "never", "without", "none", "neither", "nor"}

# Phrase-level normalisation before tokenising.
PHRASES = [
    ("money back", "refund"),
    ("per month", "monthly"),
    ("each month", "monthly"),
    ("every month", "monthly"),
    ("free of charge", "free"),
    ("at no cost", "free"),
    ("cannot", "can not"),
    ("can't", "can not"),
]

NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12",
}

SYNONYMS = {
    "purchase": "buy", "purchased": "buy", "bought": "buy", "buying": "buy",
    "cost": "price", "costs": "price", "fee": "price", "fees": "price",
    "charge": "price", "charges": "price",
    "customers": "customer", "users": "user", "monthly": "month",
    **NUMBER_WORDS,
}

# Stemmed antonym pairs: claim says one side, reference says the other.
ANTONYMS = [
    ("includ", "exclud"),
    ("support", "unsupport"),
    ("availabl", "unavailabl"),
    ("permit", "prohibit"),
    ("allow", "deny"),
    ("free", "paid"),
    ("open", "clos"),
    ("requir", "option"),
    ("weekday", "weekend"),
]

TIME_UNITS = {"day", "week", "month", "year", "hour", "minute", "second"}

# Verbs that signal a new clause after "and" when splitting claims.
CLAUSE_VERBS = {
    "is", "are", "was", "were", "has", "have", "includes", "offers",
    "supports", "provides", "costs", "allows", "requires", "comes",
    "contains", "features", "starts", "ends", "opens", "closes",
    "ships", "arrives", "syncs", "works", "lets", "gives", "adds",
}

SUPPORTED_COVERAGE = 0.65   # ~two-thirds of claim tokens must be covered
RELATED_COVERAGE = 0.35     # below this the reference is simply silent
CONTRADICTION_COVERAGE = 0.45


@dataclass
class ClaimResult:
    claim: str
    verdict: str
    evidence: str
    reason: str

    def to_dict(self) -> dict:
        return {
            "claim": self.claim,
            "verdict": self.verdict,
            "evidence": self.evidence,
            "reason": self.reason,
        }


@dataclass
class Report:
    results: list[ClaimResult] = field(default_factory=list)

    @property
    def summary(self) -> dict:
        counts = {verdict: 0 for verdict in VERDICTS}
        for result in self.results:
            counts[result.verdict] += 1
        return {"claims": len(self.results), **counts}

    def summary_line(self) -> str:
        s = self.summary
        return (
            f"{s['claims']} claims · {s['supported']} supported · "
            f"{s['contradicted']} contradicted · {s['unsupported']} unsupported"
        )

    def to_dict(self) -> dict:
        return {
            "results": [r.to_dict() for r in self.results],
            "summary": self.summary,
        }


# --------------------------------------------------------------------------
# Text normalisation
# --------------------------------------------------------------------------

def _normalise_text(text: str) -> str:
    text = text.lower().replace("’", "'").replace("‘", "'")
    text = text.replace("n't", " not")
    for phrase, replacement in PHRASES:
        text = text.replace(phrase, replacement)
    text = re.sub(r"(\d),(\d)", r"\1\2", text)  # 1,000 -> 1000
    return text


def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 5 and word.endswith("ing"):
        word = word[:-3]
    elif len(word) > 4 and word.endswith("ed"):
        word = word[:-2]
    elif len(word) > 4 and word.endswith("es"):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if len(word) > 4 and word.endswith("e"):
        word = word[:-1]
    return word


def _tokens(text: str) -> dict[str, str]:
    """Content tokens as {stem: original word}, stopwords removed."""
    found: dict[str, str] = {}
    for raw in re.findall(r"[a-z]+|\d+(?:\.\d+)?", _normalise_text(text)):
        if raw in STOPWORDS:
            continue
        word = SYNONYMS.get(raw, raw)
        found.setdefault(_stem(word), raw)
    return found


def _numbers(text: str) -> set[str]:
    values = set()
    for raw in re.findall(r"\d+(?:\.\d+)?", _normalise_text(text)):
        values.add(str(int(float(raw))) if float(raw).is_integer() else raw)
    for word in re.findall(r"[a-z]+", _normalise_text(text)):
        if word in NUMBER_WORDS:
            values.add(NUMBER_WORDS[word])
    return values


def _is_negated(text: str) -> bool:
    words = set(re.findall(r"[a-z]+", _normalise_text(text)))
    return bool(words & NEGATIONS)


def _temporal_scope(text: str) -> tuple[str, str] | None:
    """('after', '30') from "after 30 days"; number words included."""
    match = re.search(
        r"\b(after|before|within)\s+(\d+|" + "|".join(NUMBER_WORDS) + r")\b",
        _normalise_text(text),
    )
    if not match:
        return None
    return match.group(1), NUMBER_WORDS.get(match.group(2), match.group(2))


def _complementary_scopes(claim: str, reference: str) -> bool:
    """'No refunds after 30 days' agrees with 'refunds within 30 days':
    a negation scoped to one side of a deadline is not a flip."""
    claim_scope, ref_scope = _temporal_scope(claim), _temporal_scope(reference)
    if not claim_scope or not ref_scope or claim_scope[1] != ref_scope[1]:
        return False
    return {claim_scope[0], ref_scope[0]} in ({"after", "within"}, {"after", "before"})


def split_sentences(text: str) -> list[str]:
    sentences: list[str] = []
    for line in text.splitlines():
        line = re.sub(r"^\s*[-*•]\s*", "", line).strip()
        if not line:
            continue
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", line)
        sentences.extend(p.strip() for p in parts if p.strip())
    return sentences


def _split_clause(sentence: str) -> list[str]:
    """Split one sentence into atomic claims (one fact per claim)."""
    for separator in ("; ", ", and ", ", but ", " but "):
        if separator in sentence:
            pieces = []
            for part in sentence.split(separator):
                pieces.extend(_split_clause(part))
            return pieces
    # Bare "and": split only when both sides look like clauses, so
    # "terms and conditions" and "Hindi and English" stay together while
    # "costs $12 and includes 100 GB" becomes two claims. Numbers stay
    # attached to the claim they belong to.
    match = re.search(r"\s+and\s+", sentence)
    if match:
        left, right = sentence[: match.start()], sentence[match.end():]
        right_words = re.findall(r"[a-z]+", right.lower())
        right_is_clause = bool(
            set(right_words[:3]) & CLAUSE_VERBS
            or _numbers(right)
        )
        if len(left.split()) >= 3 and len(right.split()) >= 3 and right_is_clause:
            return _split_clause(left) + _split_clause(right)
    return [sentence]


def split_claims(answer: str) -> list[str]:
    claims: list[str] = []
    for sentence in split_sentences(answer):
        for piece in _split_clause(sentence):
            claim = piece.strip().strip(".!?").strip()
            if len(_tokens(claim)) >= 2:
                claims.append(claim)
    return claims


# --------------------------------------------------------------------------
# Judgement
# --------------------------------------------------------------------------

def validate_result(result: ClaimResult, reference: str) -> None:
    """Evidence rule: supported/contradicted must quote the reference."""
    if result.verdict not in VERDICTS:
        raise ValueError(f"unknown verdict: {result.verdict!r}")
    if result.verdict in ("supported", "contradicted"):
        if not result.evidence.strip():
            raise ValueError(
                f"{result.verdict} verdict without evidence: {result.claim!r}"
            )
        if result.evidence not in reference:
            raise ValueError(
                f"evidence is not a quote from the reference: {result.evidence!r}"
            )
    if result.verdict == "unsupported" and result.evidence.strip():
        raise ValueError("unsupported verdict must carry empty evidence")


def _judge_claim(claim: str, reference_sentences: list[str]) -> ClaimResult:
    claim_tokens = _tokens(claim)
    if not reference_sentences:
        return ClaimResult(
            claim, "unsupported", "",
            "The reference document is empty, so nothing can support this claim.",
        )

    # Retrieve the reference sentence covering most of the claim.
    best_sentence, best_shared, best_coverage = "", set(), 0.0
    for sentence in reference_sentences:
        shared = set(claim_tokens) & set(_tokens(sentence))
        coverage = len(shared) / len(claim_tokens) if claim_tokens else 0.0
        if (coverage, len(shared)) > (best_coverage, len(best_shared)):
            best_sentence, best_shared, best_coverage = sentence, shared, coverage

    if best_coverage < RELATED_COVERAGE:
        return ClaimResult(
            claim, "unsupported", "",
            "No sentence in the reference covers this claim; the document "
            "is silent on it, whether or not it is true in the world.",
        )

    ref_tokens = set(_tokens(best_sentence))

    if best_coverage >= CONTRADICTION_COVERAGE:
        # Antonym flip: "included" vs "excluded", "free" vs "paid", ...
        for side_a, side_b in ANTONYMS:
            flipped = (side_a in claim_tokens and side_b in ref_tokens) or (
                side_b in claim_tokens and side_a in ref_tokens
            )
            if flipped and len(best_shared - {side_a, side_b}) >= 2:
                return ClaimResult(
                    claim, "contradicted", best_sentence,
                    "The reference states the opposite of this claim.",
                )
        # Negation flip: "is included" vs "is not included".
        if (
            _is_negated(claim) != _is_negated(best_sentence)
            and best_coverage >= 0.5
            and not _complementary_scopes(claim, best_sentence)
        ):
            return ClaimResult(
                claim, "contradicted", best_sentence,
                "The reference negates what this claim asserts (or vice versa).",
            )
        # Number mismatch: "45 days" vs "30 days" is contradicted,
        # not close enough. Partial matches stay unsupported below.
        claim_numbers, ref_numbers = _numbers(claim), _numbers(best_sentence)
        if claim_numbers and ref_numbers and claim_numbers.isdisjoint(ref_numbers):
            non_number = {t for t in claim_tokens if not t[0].isdigit()}
            shared_non_number = {t for t in best_shared if not t[0].isdigit()}
            if non_number and len(shared_non_number) / len(non_number) >= 0.5:
                return ClaimResult(
                    claim, "contradicted", best_sentence,
                    f"The claim says {', '.join(sorted(claim_numbers))} but the "
                    f"reference says {', '.join(sorted(ref_numbers))}.",
                )
        # Unit mismatch with the same number: "30 weeks" vs "30 days".
        claim_units = set(claim_tokens) & TIME_UNITS
        ref_units = ref_tokens & TIME_UNITS
        if claim_units and ref_units and claim_units.isdisjoint(ref_units):
            return ClaimResult(
                claim, "contradicted", best_sentence,
                f"The claim uses {', '.join(sorted(claim_units))} but the "
                f"reference uses {', '.join(sorted(ref_units))}.",
            )

    if best_coverage >= SUPPORTED_COVERAGE:
        return ClaimResult(
            claim, "supported", best_sentence,
            "The reference states this; the quoted span is the evidence.",
        )

    missing = [claim_tokens[t] for t in claim_tokens if t not in best_shared]
    return ClaimResult(
        claim, "unsupported", "",
        "The reference mentions related terms but does not state: "
        + ", ".join(missing[:5])
        + ". Partial overlap is not support.",
    )


def check(reference: str, answer: str) -> Report:
    """Verdict every claim in ``answer`` against ``reference`` only."""
    reference_sentences = split_sentences(reference)
    report = Report()
    for claim in split_claims(answer):
        result = _judge_claim(claim, reference_sentences)
        validate_result(result, reference)
        report.results.append(result)
    return report
