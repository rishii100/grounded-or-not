# Grounded or not

A small checker that verdicts every claim in an AI answer against a reference
document — and only against that document. Each claim gets one of three
verdicts, always with a reason:

- **supported** — the reference states it; the exact supporting span is quoted.
- **contradicted** — the reference states something incompatible; that span is quoted.
- **unsupported** — the reference is silent. Evidence is empty on purpose:
  the silence is the finding. A claim that is true in the world but absent
  from the document is still `unsupported`, because this checks grounding,
  not truth.

No dependencies, no API keys: Python 3.10+ standard library only, so every
verdict is deterministic and reproducible in tests.

## Run it

```bash
python3 -m grounded --examples                      # the three example cases
python3 -m grounded --reference ref.txt --answer answer.txt
python3 -m grounded --reference ref.txt --answer answer.txt --json
python3 -m unittest discover -s tests -v            # 23 tests
```

Sample output (example case 2):

```text
[CONTRADICTED] You can get a refund within 45 days of purchase
  evidence: "Refunds are available within 30 days of purchase."
  reason: The claim says 45 but the reference says 30.
[SUPPORTED] Refunds go back to the original payment method
  evidence: "Refunds go back to the original payment method within 5 business days."
  reason: The reference states this; the quoted span is the evidence.
2 claims · 1 supported · 1 contradicted · 0 unsupported
```

Or as a library:

```python
from grounded import check

report = check(reference_text, answer_text)
for result in report.results:
    print(result.verdict, result.claim, result.evidence)
print(report.summary_line())
```

## Live demo

**https://grounded-or-not-one.vercel.app**

[`index.html`](index.html) is a small demo page (paste a reference and an
answer, see verdicts with evidence) backed by
[`api/check.py`](api/check.py), a serverless endpoint that reuses the exact
same Python checker as the CLI — one source of truth, no duplicated logic in
JavaScript. Deployed on Vercel from this repository.

## How it works

1. **Split** the answer into atomic claims — one fact per claim. Conjunctions
   split when both sides look like clauses ("costs $12 per month **and**
   includes 100 GB" → two claims), but not for plain noun pairs ("Hindi and
   English" stays together). Numbers stay attached to their claim.
2. **Retrieve** the reference sentence covering most of the claim's content
   tokens (light stemming and a small synonym map, so "money back" can match
   "refunds" and "three" matches "3").
3. **Judge** against that sentence only, in a fixed order:
   antonym flips (included/excluded, free/paid, weekday/weekend) →
   negation flips (included vs *not* included, with a guard for
   deadline-scoped negation: "no refunds **after** 30 days" agrees with
   "refunds **within** 30 days") → number mismatches ("45 days" vs "30 days"
   is contradicted, not close enough) → unit mismatches ("30 weeks" vs
   "30 days") → coverage: at least ~two-thirds of the claim's content tokens
   must be covered for `supported`; partial overlap is `unsupported`, with
   the unstated terms named in the reason.
4. **Validate** the evidence rule before returning: a `supported` or
   `contradicted` verdict without a verbatim quote from the reference raises
   an error, and an `unsupported` verdict carrying evidence does too.

## Example cases

Three self-written cases in [`examples/`](examples/), each with expected
verdicts, run end-to-end by `--examples` and by the test suite:

1. **Clean support plus one invention** — two facts repeated correctly, then a
   plausible feature the document never mentions → supported, supported,
   unsupported.
2. **Numeric contradiction** — the answer confidently says 45 days where the
   document says 30 → contradicted, with the document's number quoted.
3. **Negation trap** — the document says travel is *not* included, the answer
   claims it is → contradicted. This catches checkers that only do keyword
   overlap.

## Where it breaks (known limitations)

I probed these rather than guessing; they are the honest edges of a
token-overlap judge:

- **Extra modifiers can slip through.** "Includes 100 GB of *encrypted*
  storage" against "includes 100 GB of storage" verdicts `supported` —
  coverage is high and the one invented adjective is not weighted. A
  stricter rule would need to know which tokens are load-bearing.
- **Paraphrase beyond the synonym map** (e.g. "won't break the bank" for a
  low price) falls to `unsupported`. That is the safe direction for a
  grounding checker, but it is still a miss.
- **Claims spanning several reference sentences** are judged against the
  single best sentence, so a claim stitched from two sentences can come back
  `unsupported` even though the document supports it jointly.
- **Negation scope** is handled for deadline phrasing only; nested or
  double negations can still flip a verdict.
- **Claim splitting** is heuristic on nested clauses and lists; a compound
  claim that fails to split gets one verdict for two facts.
- Comparisons and implications ("cheaper than the rival plan", "so it must
  include support") are not reasoned about — they land on overlap alone.

## Next steps

- A small labelled eval set (claim, reference, gold verdict) to measure
  verdict accuracy and tune the coverage thresholds instead of hand-setting
  them.
- An optional LLM judge behind the same interface, with this deterministic
  checker as the baseline it has to beat on the eval set — and the same
  evidence-quote validation applied to its output, since a judge that
  cannot quote its evidence should not be trusted either.
- Multi-sentence evidence: allow a claim to cite two spans when neither
  alone covers it.
