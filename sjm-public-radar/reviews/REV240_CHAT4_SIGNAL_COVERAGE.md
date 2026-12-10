# Rev240 Chat4 — expanded non-fee signal coverage

**Status:** isolated candidate; not deployed, not merged.  
**Branch:** `radar-rev240-chat4-signal-coverage-isolated-20261210`  
**Parent branch:** `radar-rev240-chat4-fee-negation-isolated-20261210`  
**Purpose:** extend country, work-language, special-consent and professional-profile signal recognition without changing eligibility or submission behavior.

## Candidate changes

The candidate modifies only the body of `sjm_ops.radar_mundial_filter_signals_v2(text,text,text)` already under review in PR #7. It broadens phrase recognition for:
- country restrictions: based/located/resident requirements, US-based-only listings, explicit country names in declared location headings, legacy `colombia_explicit` evidence, right-to-work language, EU and selected destination-country constraints, Spanish resident restrictions; worldwide plus explicit remote-workplace evidence is recognized as global_remote, but an explicit country restriction takes precedence;
- English requirements: professional working proficiency, proficiency/command wording, intermediate and upper-intermediate levels, B2/C1/C2 references, written/spoken English, bilingual requirements, English as the working language, and duties to communicate/respond in English. Clause-level checks distinguish required English from optional, preferred or “a plus” mentions;
- special consent: voice/audio/video recording consent, personal-data processing consent, biometric information, participant releases, consent forms, image/likeness releases and background-check consent;
- professional profile: university/college degrees, diplomas, professional qualifications, personal-trainer/fitness-instructor qualifications, certified-trainer wording, coaching/training experience expressed in words or possessive form, and exercise-science credentials.

These are review signals only. No rule grants eligibility. Unknown location/language/consent/profile remains unconfirmed and requires human review.

## Verification — PostgreSQL 17.11

GitHub Actions run [48666776612](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48666776612): **success**.

Exact PASS notices:
- 34 fee cases, 5 signal-contract checks, original Rev240 QA case, and 4 ACL checks.
- 41 non-fee signal cases across country, language, consent and profile.
- Production triage tick and preparation sync route unknown requirements to human review; no eligibility confirmation, stage change, receipt, claim, or external submission.
- Rollback restores the authoritative original filter and preserves restricted API-role ACLs.
- The final run includes the alias-normalization fixture and passes the complete fee, non-fee, integration and rollback suites.

The integration harness uses read-only production function snapshots from the previous verified review:
- triage tick MD5: `568ecd02d495d50d5bab9c0471fa194f`
- preparation sync MD5: `bfaa39b39a4281ae360bb1c30b5876c0`

## Dependency and deployment boundary

This branch is intentionally based on the fee-negation candidate branch. PR #8 is intended to target PR #7's branch, not `main`, so the signal-coverage change can be reviewed as a dependent increment. Merge order must be PR #7 first, then PR #8 after rebasing/re-targeting if needed.

No Supabase production DDL or data writes, deployment, merge, permissions change, schedule change, stage change, dispatch, or external submission was performed.
