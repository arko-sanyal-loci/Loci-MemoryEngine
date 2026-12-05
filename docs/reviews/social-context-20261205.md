# Social context planning: explicit circumstances, not country profiles

Optional **pure arithmetic** source stage on local base
`fbcefc5d2343b38f152659aed5c3ea5a95fc5de3`, tree
`2e4e32e24ea856d5e5e52e97e02a6da2f1e26752`. No calendar action, messages,
private record access, model, GPU work, weight update, database, production facade
or frozen-study rerun. Existing QOL proxy dimensions are unchanged: raw time/money
measurements are not silently converted to autonomy, happiness or worth scores.

## What is implemented

`loci_engine.social_context` provides immutable `UTCInterval`, `TimeReport`,
`MoneyReport`, `CommunicationPreference`, `InstitutionRelationship`,
`StatedSocialContext`, `ScheduleProposal`, and `assess_social_plan`.

Contexts contain explicitly supplied assessment periods and IANA display timezone,
preferred work windows, care/commute/offline constraints, observed and desired paid
minutes, separately stated unpaid minutes, budget and channel availability.
Communication preferences have source/revision references. Institution reporting,
peer and collaboration relationships have institution/subject/other-party/source/
revision references. These are **attributed statements**, never grants, verified
reporting lines, inferred cultural traits or graph-based rankings of persons.
Changing a title/reports-to relationship does not change scheduling arithmetic or
permission. No nationality, country, ethnicity, wealth, gender or emotion inference
field exists, and no national schedule/cultural lookup is loaded.

Intervals must be explicit minute-aligned `datetime.timezone.utc` instants.
Resolve local/nonexistent/ambiguous DST times separately before constructing them;
this library will not guess a local offset or recurrence. IANA zone is a display
label, not evidence of jurisdiction, identity, nationality or legal applicability.
Windows and proposals are bounded and within the same explicit assessment period.
Overlapping context windows use their union; duplicate records and overlapping
proposed appointments fail. The366-day horizon,128 interval cap and monetary bound
are computational limits, **not human work limits or socioeconomic thresholds**.

## Metric vector and missingness

- Proposed, inside-preferred and outside-preferred minutes. Preferred windows
  are stated preferences, not a model's inferred work schedule.
- Care, commute and offline overlaps separately, plus union overlap across known
  constraints. Unknown categories remain unknown; combined coverage is marked
  incomplete instead of treating missing diaries as free time.
- Signed **observed-minus-desired paid minutes** only when both explicit reports
  use the exact assessment period. Positive/negative gap is not a wellbeing score
  or proof the person wants more/less work. Separately supplied unpaid burden is
  not added to paid/commute/care measures that may overlap.
- Budget shortfall in integer minor units only when exact currency labels and
  periods match. No FX conversion, purchasing-power comparison or wealth estimate.
  Three-letter labels are syntax-checked, not an independent currency registry.
- Whether a proposed channel appears in the stated available channels. Unknown
  channel or availability remains unknown; lack of a resource is not a person label.

Explicit zero differs from unknown (`None`); period/currency mismatches produce
incomparability reasons rather than fabricated gaps. No single QOL scalar, weights,
optimum schedule, desired-hour default or population-to-person inference exists.
Empty preferred windows explicitly contain no preferred time; absent windows do
not imply unlimited availability. Slots can be empty (a no-interruption proposal).

`serious_harm=True` always produces `immediate_human_review_required`, independent
of norms, reporting hierarchy, scarcity or scheduling preference. False is merely
`no_serious_harm_reported_by_caller`, **never authorization**; unknown is unassessed.
The code neither classifies harm nor contacts anyone. Every output denies action,
persistence, population inference, validated QOL measurement and production
admission. All contexts remain explicitly supplied/unverified attribution.

## Evidence and legal boundary

The bounded10-source official/primary ledger and reading-depth memo are in
`research/social_context/20261205/`. They preserve denominators, publication/data
years, methods and limitations. Later selected ILO PDF methods/pages were inspected;
the report's historical main-job hours use2019 population weights with older source
surveys, not a current individual norm. OECD warns against interpreting annual
hours as comparable same-year country-level rankings. WHO/ILO55-hour population
associations are not a personal risk score. These references inform **boundaries**,
not constants or weights in this implementation. No full-book/exhaustive cultural
review or independent replication is claimed.

Observed average working time, statutory rights and an individual's preferred
hours are distinct. This module does **not** evaluate employment law or accept
legal-rule configuration; `legal_assessment_performed=False`. A legal assessment
requires verified jurisdiction, employment applicability, effective dates and
current authoritative rules outside this API. Unknown/dated/guessed rules cannot
be applied here. No40/48/55-hour default, cultural willingness, poverty-based
permission waiver or universal human average is configured.

## Scope and future privacy admission

Exact context/proposal Identity equality rejects accidental cross-principal,
workspace or work/personal combinations, but labels are **not authentication**.
Source IDs/revisions are attribution metadata, not checked current records or
consent. This pure helper is not a safe private-data endpoint. Real use requires
an independently reviewed TenantAccess/current purpose-specific source-admission
wrapper, canonical current citations, revocation/deadline checks and third-party
privacy handling. No boolean permission shortcut, transport, reader, cache,
profile database, live calendar or role-based access system was added.

Synthetic tests cover exact overlap/union, explicit zero versus unknown, paid and
unpaid separation, period/currency mismatch, resource availability, attributed
institution/preference metadata without authority, scope mismatch, harm tri-state,
UTC/DST/invalid timezone rejection, duplicate/overlap/bounds, malformed numeric
values and immutable inputs. They demonstrate arithmetic and schema behavior,
not measured human QOL benefit, country comparison, calibrated health risk or
production readiness.

Final focused checks: **31 tests and157 subtests passed**, comprising15 new social
context cases, existing QOL checks and both integrity-manifest tests. Push lint
reports no new errors (12 known unused warnings). All scenarios are fictional
and all numbers in the module are units or engineering bounds, not population
working-hour constants. Attributed communication/relationship text remains
untrusted context data; it must not become a privileged system instruction.
