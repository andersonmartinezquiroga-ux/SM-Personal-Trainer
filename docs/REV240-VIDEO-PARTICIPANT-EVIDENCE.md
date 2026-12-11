# REV240 — YPAI Spanish Conversation Video Participant: public evidence and material terms

**Isolated branch:** \`rev240-chat9-ypai-spanish-video-evidence-isolated\`  
**Base:** Speech read-only branch head \`133cadde3c26842d638316876c7c7a91d840f124\`  
**Production case:** \`radar3:employment:ypai-spanish-conversation-video-co-20261125\`  
**Official vacancy:** https://freelancer.ypai.ai/jobs/openings/conversation-video-spanish-co

## Public vacancy checked 10 December 2026

The exact YPAI listing currently says Applications open, Spanish, Remote Colombia, Freelance, typical project pay COP 25,000–35,000 per participant hour, paid after approved work, and payment via PayPal, Wise or bank transfer. It says no fee is charged to the participant at any stage. Work involves scheduled solo or paired video conversations, simple topic prompts, camera and microphone, stable internet, and a quiet, well-lit space. It requires native or near-native Spanish and age 18+. Recording only happens after separate, explicit session consent. Applying does not guarantee project work.

The application form asks for full name, email, country, optional state and city, whether Spanish is the first language, English level, highest education, field of study, profession, specialty, years in profession, prior AI-training work and categories of experience. CV is optional (up to 5 MB). Application privacy consent is required; applying creates a YPAI Freelance profile. The form says the application and any CV are deleted no later than two years after applying. Application consent is distinct from recording consent.

## Public sources recorded for provenance

1. Exact vacancy: https://freelancer.ypai.ai/jobs/openings/conversation-video-spanish-co
2. Current Contributor Terms of Service (last updated September 2026): https://ypai.ai/terms/contributors/
3. YPAI Privacy Notice (last updated November 8, 2026): https://ypai.ai/privacy/
4. Norwegian government Brønnøysund Register Centre: https://virksomhet.brreg.no/en/oppslag/enheter/933915778

The government registry identifies YOUR PERSONAL AI AS, organisation number 933 915 778, registered in Norway. It corroborates the legal entity, not the specific vacancy or a promise of paid work. The terms and privacy notice are company-authored and are not independent third-party endorsements. The vacancy itself is the controlling source for role, location, pay and fee terms.

## Material contributor terms — must be knowingly reviewed before accepting

The current contributor terms say:
- The contributor is an independent contractor, not an employee, and receives no employee benefits.
- YPAI does not guarantee task volume or earnings and may pause or close a project.
- Each contribution is reviewed; rejected contributions are unpaid.
- The rate in the project brief is exclusive of payment-provider/bank fees and taxes owed by the contributor.
- The contributor is responsible for applicable taxes, social-security contributions, registrations and reporting where they live.
- For each contribution, the contributor grants YPAI a worldwide, perpetual and irrevocable (to the extent law allows) licence. It is non-exclusive, royalty-free beyond the initial accepted-contribution payment, and sublicensable to customers, affiliates, licensees, subprocessors and successors.
- Permitted purposes include training, fine-tuning, evaluation, benchmarking, commercial AI product development, research, quality assurance and inclusion in datasets licensed, sold or otherwise made available to third parties. Contributions may be modified and transformed.
- The licence begins on submission of a contribution, not merely by viewing this public listing. The terms say accepted-contribution licences continue after account closure.
- Consent may be withdrawn for a project, but withdrawal is not retroactive. It does not undo processing already completed or require retraining/removal of models already trained. Where copies were delivered to a customer, deletion is governed by that customer contract.
- The terms are governed by Norwegian law, with Oslo District Court specified for disputes, subject to mandatory consumer rights.

These terms are broader than a one-time video recording for one buyer. They are not automatically unacceptable, but they are material and must not be accepted on the owner's behalf. The isolated code therefore records the terms as disclosed while hard-coding owner acceptance to false. No submission or recording is authorised.

## Privacy and recording gate

The privacy notice says that before a recording, a project notice should identify what is recorded, purposes and legal basis, whether data is for one customer or a licensable dataset, relevant recipients, international access, retention, payment terms and rights. Some YPAI-controlled datasets may be licensed to more than one authorised buyer. That does not establish that this specific vacancy's recordings will be licensed: the project-specific notice must answer that before any recording consent.

**Retention clarification needed:** the vacancy form says the application and CV are deleted no later than two years after applying. The general privacy notice separately lists unsuccessful recruitment applications as six months after the recruitment decision, or up to 12 months in a separate talent pool with permission. These may concern different record categories or be inconsistent. Ask YPAI to explain in writing how the vacancy-specific two-year statement relates to the general retention table before submitting if this matters to you.

Do not agree to a session until the project notice, recipients, usage, retention, withdrawal method and payment conditions are understood. Do not record other people without their information and authorisation.

## Existing database case — read-only audit

A read-only Supabase audit found the exact case already exists; no new case was created:
- case key: \`radar3:employment:ypai-spanish-conversation-video-co-20261125\`;
- item key: \`F360-AUTO-9ac6d0d85444b3604d639e7916cea5e3\`;
- current station: 5; state: blocked;
- latest blocker: \`INSUFFICIENT_INDEPENDENT_EVIDENCE\`;
- current proof: Colombia=true, online=true, Spanish=true, free path=true, mandatory upfront fee=false;
- current proof's \`evidence_refs\` contain only two references, both tied to the same employer listing/browser inspection;
- Station 5 requires at least three evidence references and a passing Station 5 event after the proof;
- the read-only eligibility helper currently returns false;
- no owner review, fresh authenticated form preflight or fresh case-specific consent approvals exist.

The four public sources are documented in this isolated branch only. They have **not** been inserted into the production evidence row, and the Station 5 gate has **not** been executed. This branch deliberately does not change production state.

## Applicant-specific checks still needed

Public role fit is not personal approval. The owner must personally confirm:
- Spanish is first language or native/near-native;
- camera, microphone, stable internet, quiet and well-lit location;
- availability for scheduled batches;
- all application answers are accurate;
- application privacy consent is accepted knowingly;
- the contributor terms are acceptable;
- project-specific recording terms are acceptable before recording.

## Offline contract

\`sjm-executor/video_participant_evidence_contract.py\` validates the exact vacancy, current contributor terms, privacy notice and government registry URLs, source-domain diversity, case/URL pinning, Colombia/remote/Spanish/no-fee facts, pay range, consent requirements and material contributor terms. A positive result means only \`public_evidence_packet_validated_only\`. It hard-codes owner acceptance of terms, applicant qualification, database Station 5, application, claim, submission and recording as false.

Tests use synthetic packet data and deny all network access. No Supabase connection, public browser, application form, external submission, recording, deployment, permission change or expense is part of this branch.
