# Authenticity & content rules

## Enforced in code
- **Verified facts only.** A nostalgia scene must cite a fact whose status is `verified`, and a fact can only be verified once it has at least one source. Editing a verified fact's claim, dates, sources or script line sends it back to `candidate`.
- **No invented numbers.** Every number or year in a scene's narration or on-screen text must appear in that scene's cited fact (its claim or year). This applies to LLM drafts, offline drafts and manual edits alike.
- **Scope labels.** Each fact is tagged national, Mumbai-specific, regional, international→popular in India, or global. The LLM prompt forbids upgrading a fact's scope, and the UI shows scope next to every fact.
- **Restricted products.** Tobacco, hookah and alcohol terms are blocked unless the cited fact is a documentary `nightlife` fact.
- **Mumbai means Mumbai.** Episodes in a Mumbai series need at least 2 verified Mumbai-scoped facts; national facts alone are refused.
- **Uniqueness.** A script that is too similar to another episode's script, or that repeats a hook, is rejected.
- **Human approval.** Approval applies to one exact rendered file and is voided by a re-render or a caption edit. Automatic approval stays off until someone types a confirmation in Settings.
- **AI disclosure.** Reels are published with Instagram's AI-info label (`is_ai_generated`) by default.

## Editorial rules (people check these)
- Don't reproduce TV episodes, film footage, posters, characters or theme songs. Name a show or product; don't depict it.
- No logos or brand marks in visuals. The built-in illustrator draws unbranded objects, and image prompts forbid logos.
- Prices only when a dated source states them (for example, the iPhone 3G's Indian launch price is sourced twice).
- Nightlife history stays documentary and age-appropriate.
- Music: the original synthesised score, or tracks with a recorded licence.

## Seed research
16 facts were verified on 2026-12-19 against the sources listed in `backend/app/seed/facts.json`. Notes on each fact flag source disagreements, for example 1997 vs 1998 for Snake's debut and Feb vs May 2005 for Doraemon's Indian premiere. The 24 `cand-*` items are unsourced leads (Hannah Montana, Ben 10, mall openings, Irani cafés and others). They are deliberately unusable until someone researches and verifies them, so episodes in S01 *Mumbai Nostalgia* and S04 *Street Culture* will refuse to generate until more Mumbai facts are verified.
