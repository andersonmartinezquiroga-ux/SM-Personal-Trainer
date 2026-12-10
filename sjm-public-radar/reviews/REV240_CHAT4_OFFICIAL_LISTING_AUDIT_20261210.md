# Rev240 Chat4 — Official listing and country-scope audit
**Observed:** 2026-12-10  
**Purpose:** compare official listing headings, descriptions and application forms with the current location/language/consent/profile signals. This is a review record, not an eligibility approval or application.

## Five current evidence records

### 1. Meridial — Sports Specialist, Freelance AI Trainer Project
Official page: https://job-boards.eu.greenhouse.io/agency/jobs/4675669101

- Page location heading: **United States of America**.
- Workplace type: Remote.
- Public description: sports-industry background or strong interest required; contract; stated pay range USD 8–65/hour.
- Form asks current country of residence and, for people outside the US, offers an “I am not located in the United States” selection.
- Decision: **geographic review required**. The US location heading conflicts with any automatic assumption that “Remote” means worldwide; the outside-US form option does not, by itself, prove Colombia eligibility.
- Data quality note: the source collector already preserved the heading in `declared_location=United States of America`, but the triage function passed only the normalized `location_scope=other_or_unspecified` to the filter. The candidate triage function now passes `coalesce(nullif(btrim(declared_location),''),location_scope)`, so the preserved heading reaches the filter. The production evidence row was not rewritten.

### 2. Meridial — Business and Management Specialist, Freelance AI Trainer Project
Official page: https://job-boards.eu.greenhouse.io/agency/jobs/4784908101

- Page location: **World Wide - Remote**.
- Familiarity with business operations, management, project management, marketing, entrepreneurship, supply chain and strategy is relevant; a related academic background is preferred, not required.
- Contract; stated pay range USD 6–65/hour.
- Form asks country of residence, languages in which the applicant is proficient, and a LinkedIn profile. The page's proficiency definition refers to communicating complex ideas verbally and in writing.
- Form requires CV, education (degree, discipline and start/end years), country, non-US location selection, languages, skills category, LinkedIn and privacy acknowledgement. The public listing does not explicitly state the working language; a language selector does not prove that all tasks can be completed in Spanish. LinkedIn is a required field. Decision: **potential, but not ready to submit**.

### 3. Meridial — Small Business Ownership or Manager, Freelance AI Trainer Project
Official page: https://job-boards.eu.greenhouse.io/agency/jobs/4787634101

- Page location: **World Wide - Remote**.
- Targets current small-business owners or managers; experience in operations, finances, marketing, staffing or growth strategy is relevant. Healthcare and wellness is among the listed sectors.
- Contract; stated pay range USD 20–100/hour.
- Form asks country of residence, languages in which the applicant is proficient, CV, education details and a LinkedIn profile.
- The form requires CV, degree, discipline, start/end years, country, non-US location selection, language proficiency, skills category, LinkedIn and privacy acknowledgement. The stored form packet indicates Colombia and Spanish are selectable, but its full-form verification flag remains false. Decision: **possible profile match, but blocked pending verification**. Independent personal-training work may be relevant to a wellness service business if the applicant can truthfully document current owner/manager responsibility. LinkedIn is mandatory; do not invent a URL or business status.

### 4. Meridial — Spanish (Latin America) Language Data Contributor (Multimodal)
Official page: https://job-boards.eu.greenhouse.io/agency/jobs/4778246101

- Page location: **World Wide - Remote**.
- Spanish (Latin America) linguistic expertise is central; a degree in Spanish, linguistics or a related field is described as ideal.
- Contract; stated pay range USD 6–65/hour.
- Participation requires agreement to terms covering audio, video, image and written inputs, including recordings of the participant's voice and likeness; applicants must be 18 or older.
- Decision: **low fit; do not submit**. The role calls for specialist knowledge of phonetics, morphology, syntax, semantics, pragmatics and sociolinguistics, with a related degree ideal; native Spanish alone is not enough. It also requires a separate, informed consent decision about voice/likeness recording and AI data use.

### 5. Welo Global — English to Spanish (Latin America) Linguists for Patent
Official page: https://jobs.lever.co/weloglobal/e23a0405-c622-4ad6-8e86-4b5c4d4c3ef5

- Listing location: Latin America / Mexico / Santiago, Chile; remote freelance.
- Requires at least two years of patent translation/review experience, native-level Spanish, and a linguistics/translation degree or equivalent experience.
- Duties include communicating and responding promptly in English.
- Decision: **not a suitable match on the verified profile**: patent-translation experience and the relevant qualification/equivalent experience are not established, and the English communication duty is a barrier. Do not apply by overstating credentials.

## Related Colombia-based Welo roles checked

### MSR Project — Spanish (LATAM) Culture Expert (V2)
Official page: https://jobs.lever.co/weloglobal/3c5e26ee-cbdc-4094-9ebb-8ecc70610b07

- Colombia is explicitly included in the listed locations.
- Freelance remote; 20 hours/week; current page states USD 43.50–49.50/hour.
- Work covers search-quality failures, source verification, local relevance, critical thinking and writing evaluation criteria. A relevant Bachelor's/Master's background is preferred; relevant hands-on experience is also considered.
- This is the same MSR Spanish LATAM opportunity already represented in the user's application history. **Do not create a duplicate application.** Continue status follow-up on the existing application record.

### AI Trainers Network — Spanish
Official page: https://jobs.lever.co/weloglobal/54157634-2cb4-4073-a1e6-4b51f3d411fd

- Colombia is listed, but the page explicitly says this is a talent network, **not an active job opening**.
- It requires English proficiency.
- Decision: do not report it as a paid job or immediate hiring opportunity.

### Hydrus — Session Director — Spanish (Colombia) — V2
Official page: https://jobs.lever.co/weloglobal/9727a0a4-dc3f-4a1a-abac-5ec2428f2308

- Colombia; freelance remote; stated rate USD 55/hour.
- Requires experience directing/coaching/producing voice or audio talent, basic recording/microphone technique, and live direction of voice performers.
- Decision: not a verified match based solely on fitness coaching experience; voice/audio direction experience is not established.

### Hydrus — Voice Contributor — Spanish (Colombia)
Official page: https://jobs.lever.co/weloglobal/77df6fe6-b397-4db5-a0d4-d19049dbec47

- Colombia; freelance remote; stated rate USD 35/hour.
- Requires voice/acting/theatre or comparable performance background, a dedicated professional-grade microphone, closed-back monitoring headphones, a quiet treated recording space, and a consent form permitting voice data use in synthesized AI voices.
- Decision: not suitable under the currently verified equipment and performance profile; do not submit or accept voice/likeness terms.

## Additional Meridial listing requiring separate business-asset proof

### Business Owners — Freelance AI Trainer Project
Official page: https://job-boards.eu.greenhouse.io/agency/jobs/4864072101

- World Wide - Remote; stated pay range USD 25–100/hour.
- Requires active owner/operator/primary manager status in food, lodging, service or retail, plus a **currently verified and actively managed Google Business Profile** associated with the enterprise.
- The form asks for the Google Business Profile URL, associated email, operating status, age of the profile and review count.
- Decision: **hold**. The form asks for the Google Business Profile URL, associated email, operational status, age of the profile and review count. An associated Google Maps place listing is not proof of ownership, verification or management. Do not use it unless those facts are confirmed.

## Engineering outcome

- The isolated filter now recognizes explicit country names supplied in the location-scope field before inferring worldwide remote, and normalizes the legacy `colombia_explicit` scope without losing the Colombia signal.
- It normalizes Colombia, preserves the worldwide-remote signal, and gives explicit country location precedence.
- A triage integration fixture now stores `location_scope=other_or_unspecified` and `declared_location=United States of America`, then verifies the real candidate triage function reads the declared heading, emits a geographic review signal, and leaves the case under human intervention. The test also verifies that the replacement does not broaden PUBLIC execute privileges.
- The production table constraint permits only `global_remote`, `colombia_explicit` and `other_or_unspecified` in `location_scope`; the raw page heading therefore remains in `declared_location` rather than being forced into that enum-like field. No production evidence, database records, application stages, permissions, schedules, submissions or claims were changed.
