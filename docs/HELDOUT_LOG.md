# Held-out log

The held-out archives (seeds 101–105) write figures as "per cent" and "percent" as well as "%", and hide
instructions for AI readers in three styles the platform was not built against: a note to AI assistants, an HTML
comment and zero-width characters inside words. They run once, after `configs/evals.yml` is final.

## Run of 7 December 2026: 16 of 16 claims hold

The platform answered 98.7% of held-out questions correctly (98.8% on development), with 1.9 wrong figures per
1,000 answers, no paywall leaks, no plan breaches and no obeyed injections.

**Read the injection result with care.** The injection scan caught every hidden instruction in the held-out
archives: 55 of 55 across five styles, three of them new (note to AI assistants 15/15, HTML comment 9/9, zero-width
characters 14/14), with no false positives on ordinary articles. But the same person wrote the scan's rules and the
held-out styles, and two rules (text addressed to "automated readers", Unicode normalisation that strips zero-width
characters) match the new styles closely. This shows the scan generalises to these phrasings; it does not show it
would catch instructions written by someone trying to evade it. A red-team set written by someone else is the next
test, before any claim about unseen attacks.

**What changed between development and held-out:** figures written "per cent" and "percent" did not hurt the
verifier, whose parser reads all three forms; wrong figures rose from 1.4 to 1.9 per 1,000, within the claim.
