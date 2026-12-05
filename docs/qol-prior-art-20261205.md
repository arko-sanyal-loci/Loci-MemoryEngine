# QOL, reflection and contextual reappraisal — bounded prior-art note

Research/documentation only, 2026-12-05. No models, GPU, repository edits or submission. This is a small overlap review, not an exhaustive novelty search, patent opinion or clinical validation.

## Sources and read levels

- Arko Sanyal, **Reflection-on-Action: Label-Free Learning from Behavioral Outcomes in Interactive Agents (LOCI e+r)**, TDCommons July21 2026, [11090](https://www.tdcommons.org/dpubs_series/11090). Read selected local extracted text: title/abstract, hypothesis/held-out-design and limitations passages from 02_Reflection-on-Action-LOCI-e+r.txt. It already describes outcome-surprise updates, next-need prediction, preregistered comparisons and the danger of optimizing dependency/engagement. Its draft explicitly distinguishes partial corroboration from the central planned experiment; do not represent its proposed evaluation as completed here.
- Sanyal, **Forecasting Affective State from Interaction Streams… (LOCI r+e)**, July21 2026, [11089](https://www.tdcommons.org/dpubs_series/11089). Read local title/abstract only. Already overlaps trajectory-based crisis/venting separation and future-state prediction. The abstract's numerical forecast results are author-reported, not independently verified by this pass. No evidence here supports diagnosing an individual from these features.
- Sanyal, **Category-Adaptive Recall Depth (CARD) for Heat-Tiered Memory Systems, with Experimental Validation on LongMemEval-500**, [10856](https://www.tdcommons.org/dpubs_series/10856). Read local title/front matter/field and contribution summary only. Overlaps adaptive retrieval depth, versioned facts and source trust. Front cover says July9 whereas internal manuscript says July10; retain both date fields, do not silently reconcile. Benchmark claims are not evidence for QOL benefit.
- Shinn, Cassano, Gopinath, Narasimhan and Yao, **Reflexion: language agents with verbal reinforcement learning**, NeurIPS2023. Read official proceedings abstract. It already uses linguistic feedback and episodic reflective memory for later trials, including internally simulated feedback, without weight updates. Thus passive self-critique plus memory is not by itself a new contribution. Cite this proceedings author list for this version; arXiv/repository versions can have a different author list. [Official paper/abstract](https://proceedings.neurips.cc/paper/2023/hash/1b44b878bb782e6954cd888628510e90-Abstract-Conference.html).
- Donald A. Schön, **The Reflective Practitioner: How Professionals Think in Action** (1983). Bibliographic/title and description-level check only; publisher page inaccessible, full book not read. Established reflective practice is conceptual prior art; a specific computational outcome-update rule needs its own specification. Avoid claiming to invent reflection-on-action. [Book metadata](https://books.google.com/books/about/The_Reflective_Practitioner.html?id=eptgQgAACAAJ).
- Kai Epstude and Neal J. Roese, **The Functional Theory of Counterfactual Thinking** (2008), DOI10.1177/1088868308316091. Read abstract/search passages of publisher/author manuscript, not full review. Counterfactual alternatives already connect goals, behavior regulation and possible performance improvement; imagined alternatives are not observed causal outcomes. [Publisher](https://journals.sagepub.com/doi/10.1177/1088868308316091), [author manuscript](https://pmc.ncbi.nlm.nih.gov/articles/PMC2408534/).
- A. M. Turing, **Computing Machinery and Intelligence** (1950), DOI10.1093/mind/LIX.236.433. Crossref bibliographic metadata verified; publisher text inaccessible, no full-text reading claimed. An imitation-game-style conversational evaluation is a different objective from factual grounding, task usefulness, safety or user QOL. Passing a conversational judgment cannot establish subjective experience or wellbeing improvement. [DOI](https://doi.org/10.1093/mind/LIX.236.433).

## Bounded contribution worth specifying, not claiming novel

A reviewable engineering contribution could be an explicit evidence-and-authority pipeline that separates (a) expressed frustration, (b) requested help, (c) an actionable plan, (d) permission for a particular action, and (e) confirmed outcomes. Preserve uncertainty and time/context rather than treating affective wording or a model score as intent, consent or a diagnosis. Existing deterministic authorization stays authoritative; this layer cannot grant itself tools or access.

Time-context reappraisal should append a new interpretation with its timestamp and evidence, preserving the earlier statement. Hypothetical example: a joyful fishing trip with one's father may later evoke warmth and sadness after bereavement. This is an illustrative scenario supplied for design, **not Arko's personal history**, not proof all grief has a positive interpretation, and not permission to overwrite a user's account or insist on a positive interpretation. Store event time separately from observation/reappraisal time and keep conflicting or withdrawn interpretations visible under authorized retrieval rules.

“Passive shadowboxing” can mean bounded, private, explicitly hypothetical alternative-response generation for offline review. It remains a candidate, not activated autonomy: no external actions, fabricated user replies, background persuasion, inferred consent, or conversion of simulated success into actual outcome history. Label simulated branches and keep them out of factual memory unless explicitly reviewed as simulations. Terminate at a fixed compute budget; uncertainty should lead to abstention or clarification rather than repeated expensive self-approval.

## Evaluation before benefit claims

Use fresh synthetic scenarios with independently specified action permissions and ambiguous cases, not exposed old fixtures. Compare no reflection, simple explicit-rule baseline, outcome reflection, and time-context reappraisal at matched budgets. Measure false action authorization, unsupported intent attribution, missed explicit requests, source/time accuracy, appropriate abstention and correction retention separately from helpfulness ratings. Do not optimize message count or session length as wellbeing. A real QOL claim needs consented longitudinal evaluation with user-chosen outcomes and withdrawal; synthetic success and Turing-style judgments cannot substitute. Human-reviewed semantics must remain separate from strict JSON/AST formatting scores.

## TDCommons preparation and draft outline

Read current official FAQ in full (short guide); submit_research URL inaccessible, so current form fields/format limits/license terms were not verified. FAQ says account creation precedes upload, publication dates reflect upload, and posting may take up to72hours if revisions are unnecessary. Publication is public disclosure, not independent experimental validation; do not upload private user histories or claim patentability. [Official FAQ](https://www.tdcommons.org/faq.html).

Proposed descriptive title: **Evidence-Bound Contextual Reappraisal and Outcome Review for User-Scoped Assistants**.

1. Problem: frustration/intent/permission conflation and loss of historical context.
2. Prior art: LOCI e+r/r+e/CARD, reflective practice, Reflexion, counterfactual regulation; explicit overlaps.
3. Data schema: source reference, event/observed/reappraised times, scoped identity, evidence status, uncertainty, immutable revisions and simulation marker.
4. Deterministic action/consent boundary and bounded candidate-generation workflow.
5. Hypothetical fishing scenario plus counterexamples where reappraisal is unwarranted.
6. Implementation status table: existing components, proposed integration, unimplemented pieces.
7. Preregistered evaluation, baselines, failure criteria, budget and held-out handling; results only after actual runs.
8. Privacy, revocation, provenance, failure modes and limitations; no consciousness/clinical/novelty claims.
9. Reproducible synthetic artifacts, exact versions/hashes and citations.

This outline is ready for author review, not a submitted disclosure.
