# REV240 — YPAI Spanish Conversation Video Participant: public evidence only

**Isolated branch:** \`rev240-chat9-ypai-spanish-video-evidence-isolated\`  
**Base:** Speech read-only branch head \`133cadde3c26842d638316876c7c7a91d840f124\`  
**Production case:** \`radar3:employment:ypai-spanish-conversation-video-co-20261125\`  
**Official vacancy:** https://freelancer.ypai.ai/jobs/openings/conversation-video-spanish-co

## Public listing facts checked 10 December 2026

The exact YPAI listing showed Applications open, Spanish, Remote Colombia, Freelance, typical project pay COP 25,000–35,000 per participant hour, paid after approved work, and payment via PayPal, Wise or bank transfer. It says no fee is charged at any stage. Work involves scheduled solo or paired video conversations, simple topic prompts, camera and microphone, stable internet, and a quiet, well-lit space. It requires native or near-native Spanish and age 18+. A project-specific recording consent is required. Applying does not guarantee a project.

The application form includes full name, email, country, optional state and city, whether Spanish is the first language, English level, highest education, field of study, profession, specialty, years in profession, prior AI-training work and categories of experience. CV is optional (up to 5 MB). Application privacy consent is required; the listing says applying creates a YPAI Freelance profile and application/CV data are deleted no later than two years after applying. This is a separate choice from consent to record.

## Public sources recorded for provenance

1. Exact vacancy: https://freelancer.ypai.ai/jobs/openings/conversation-video-spanish-co
2. YPAI account Terms (version 12 November 2026; account costs nothing): https://freelancer.ypai.ai/learn/terms/
3. YPAI Privacy Notice (last updated 8 November 2026): https://ypai.ai/privacy/
4. Norwegian government Brønnøysund Register Centre: https://virksomhet.brreg.no/en/oppslag/enheter/933915778

The government registry identifies YOUR PERSONAL AI AS, organisation number 933 915 778, registered in Norway. It corroborates the legal entity, not the specific vacancy or a promise of paid work. The YPAI terms and privacy notice are company-authored, not independent third-party endorsements. The vacancy itself is the controlling source for role, location, pay and fee terms.

## Privacy / recording decision gate

YPAI's privacy notice says that before a recording, a project notice should identify what is recorded, purposes and legal basis, whether content is collected for one customer or a licensable dataset, recipients, international access, retention, payment terms and rights. It describes separate consent for materially different purposes and says consent can be withdrawn for future processing. It also describes that some YPAI-controlled research/licensable datasets may be licensed to more than one authorised buyer. That does **not** establish that this specific vacancy's recordings will be licensed: the project-specific notice must answer that before any recording consent.

**Retention clarification needed:** the vacancy form says the application and any CV are deleted no later than two years after applying. The general privacy notice separately says unsuccessful recruitment applications are normally retained for six months after the decision, or up to 12 months in a separate talent pool with permission. These statements may cover different record types or be inconsistent; do not assume which period applies. Ask YPAI to explain in writing how the vacancy-specific two-year statement relates to the general retention table before submitting if this matters to you.

Do not agree to a session until the project notice, recipients, usage, retention, withdrawal method and payment conditions are understood. Do not record other people without their information and authorisation.

## Existing database case — read-only audit

A read-only Supabase audit found the exact case already exists; no new case was created:
- case key: \`radar3:employment:ypai-spanish-conversation-video-co-20261125\`;
- item key: \`F360-AUTO-9ac6d0d85444b3604d639e7916cea5e3\`;
- current station: 5; state: blocked;
- latest blocker: \`INSUFFICIENT_INDEPENDENT_EVIDENCE\`;
- current proof: Colombia=true, online=true, Spanish=true, free path=true, mandatory upfront fee=false;
- account existence is not required for this public job form;
- current proof's \`evidence_refs\` contain only two references, both tied to the same employer listing/browser inspection;
- Station 5 requires at least three evidence references and a passing Station 5 event after the proof;
- read-only eligibility helper currently returns false;
- no owner review, no fresh authenticated form preflight and no fresh case-specific consent approvals exist.

The extra terms, privacy and government registry URLs have been verified publicly and are documented here. They have **not** been inserted into the production evidence row, and the Station 5 gate has **not** been executed. This branch deliberately does not change production state.

## Applicant-specific checks still needed

Public role fit is not personal approval. The owner must personally confirm:
- Spanish is first language or native/near-native;
- camera, microphone, stable internet, quiet and well-lit location;
- availability for scheduled batches;
- the form answers (including English level, education and professional background) are accurate;
- application privacy notice is accepted knowingly;
- project-specific recording terms are acceptable before recording.

## Offline contract

\`sjm-executor/video_participant_evidence_contract.py\` validates the four exact public-source URLs, source-domain diversity, case/URL pinning, Spanish/Colombia/remote/free flags, pay range and consent requirements. A positive result means only \`public_evidence_packet_validated_only\`. It explicitly leaves database Station 5, applicant qualification, application, claim, submission and recording as false.

Tests use only synthetic packet data and deny all network access. No Supabase connection, public browser, application form, external submission, recording, deployment, permission change or expense is part of this branch.
