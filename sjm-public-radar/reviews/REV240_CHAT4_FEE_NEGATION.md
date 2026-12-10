# Rev240 Chat4 — fee-negation correction review

**Status:** isolated candidate; not deployed, not merged.  
**Branch:** `radar-rev240-chat4-fee-negation-isolated-20261210`  
**Base:** `95948231ba61b1d25d472d9a15697754488faa3c`

## Authoritative source recovered

The original migration was recovered read-only from `supabase_migrations.schema_migrations`:

- Version: `20261210024325`
- Name: `radar_mundial_revision240_filter_profile_v2`
- Source SQL MD5: `5cae46afbdef3abd2aec62db63dea1d0`
- Statements: 1
- Rollback recorded in migration history: none

The source migration does more than define the fee filter. It:
1. Guards the existing `radar_mundial_eligibility_triage_tick_v1()` and `radar_mundial_sync_preparation_action_v1()` definitions by MD5.
2. Adds `profile_signal` to the triage table with a constrained set of values.
3. Creates `radar_mundial_filter_signals_v2(text,text,text)` and revokes EXECUTE from PUBLIC.
4. Replaces the triage tick and preparation-sync functions. Their contract keeps `external_submissions=0` and `stage_changes=0`.

The source filter flags any occurrence of a fee phrase, even when the same phrase is explicitly negated. The original migration's own QA case,
`No registration fee. Spanish. Certification required.`, still expects
`fee_mentioned_review_required`. That is the false-positive defect addressed here.

## Narrow candidate

File: `sjm-public-radar/migrations/20261210_rev240_chat4_fee_negation_candidate.sql`

The candidate changes only the body of the fee-filter function. It:
- splits description text into clauses;
- suppresses a negated fee phrase only in its own clause;
- retains a positive fee phrase in a separate clause for manual review;
- leaves location, language, consent, profile and review-state classification unchanged;
- explicitly revokes EXECUTE from PUBLIC.

The live function ACL was read back as `{postgres=X/postgres}`.
`anon`, `authenticated`, and `service_role` all lack EXECUTE. The live function is immutable and has an empty search path. The candidate preserves those properties.

The candidate deliberately does not replay the original migration's table alteration, guards, triage tick, preparation-sync logic, data updates, scheduling, or dispatch behavior.

## Verification

Production PostgreSQL version was read as `17.11`. The final isolated GitHub Actions run therefore uses the matching `postgres:17.11` service image:
- Initial run: `48575607439` — success (PostgreSQL 17.11, Debian `17.11-1.pgdg13+2`).
- Expanded run: `48611514740` — success on PostgreSQL 17.11 after adding coordinated-list and plural-fee coverage.
- Integration run: `48613322752` — success on PostgreSQL 17.11, including the production triage and preparation-sync function snapshots.
- Candidate migration applied successfully on PostgreSQL 17.11.
- 34 fee-negation cases passed, including 8 additional cases for coordinated lists, mixed negated/positive clauses, and plural forms.
- 5 signal-contract checks passed, including unknown country and unknown eligibility requirements remaining in review.
- The original Rev240 QA case passed with the corrected expected fee signal.
- 4 ACL checks passed (anon, authenticated, service_role denied; postgres retains execution).
- The source-derived rollback applied successfully; the rollback smoke test reproduced the original fee false-positive and confirmed API-role ACLs remain restricted.
- The integration harness used read-only production function snapshots: triage tick MD5 `568ecd02d495d50d5bab9c0471fa194f`; preparation sync MD5 `bfaa39b39a4281ae360bb1c30b5876c0`.
- Integration assertions passed: `eligibility_confirmed=false`, `external_submissions=0`, `stage_changes=0`; unknown country/language/fee/consent/profile stay in review; pipeline remains `needs_eligibility` with human intervention; no receipt or submission claim is created.
- Candidate, integration, and rollback notices were all PASS in run `48613322752`.

A source-derived rollback was added:
`sjm-public-radar/rollbacks/20261210_rev240_chat4_fee_negation_restore.sql`.
It restores only the original filter function and its PUBLIC revoke. It does not revert triage rows, stages, dispatches, schedules, or submissions. A separate rollback smoke test verifies the original function and restricted ACL.

## Live production readback (read-only)

At the time of review:
- The production function remained unchanged and reproduced the original negation false positive.
- Five rule-v2 triage rows existed; all were still in review and their pipeline records retained `human_intervention=true`.
- Four dispatches were `REVIEW_COLLECTED_REQUIREMENTS`; one case needed an adapter.
- Zero submission authorizations and zero advanced stages. The latest synthetic unknown-requirements check against the live filter returned `other_or_unspecified`, `work_language_unconfirmed`, `fee_not_established`, `consent_requirements_unconfirmed`, `profile_unconfirmed`, and `location_review_required`.
- No active official listing evidence in the current 48-hour window contained the tracked fee phrases.
- The two checked cron jobs remained active.

## Change boundaries

No production DDL, production data writes, deployment, merge, application submission, permission change, or schedule change was performed. The candidate remains isolated pending code review and explicit deployment authorization.
