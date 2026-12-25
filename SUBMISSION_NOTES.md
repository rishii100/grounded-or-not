# Submission notes (for the ID8NXT dashboard box)

Grounded or not: a dependency-free Python checker that splits an AI answer
into atomic claims and verdicts each one against the reference document only
— supported, contradicted, or unsupported. Supported/contradicted verdicts
must quote the exact evidence span (enforced by validation); unsupported
means the document is silent, even if the claim is true in the world.
Near-miss numbers (45 vs 30 days) and negation flips (included vs not
included) are contradicted, not close enough.

Run: `python3 -m grounded --examples` for the three self-written cases
(clean support + invention, numeric contradiction, negation trap);
`python3 -m unittest discover -s tests` — 23 tests, all passing. A live
demo page (index.html + a serverless endpoint reusing the same checker) is
live at https://grounded-or-not-one.vercel.app, deployed on Vercel from
the repo.

Known limits, probed and documented in the README: an invented modifier can
slip through when core coverage is high, paraphrase beyond the synonym map
falls to unsupported, and claims spanning multiple reference sentences are
judged against the best single sentence. Next step would be a labelled eval
set to measure verdict accuracy and tune thresholds, then an optional LLM
judge behind the same interface, held to the same evidence-quote rule.
