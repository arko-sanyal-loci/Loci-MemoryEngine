# Local GPU context-selection results — 5 December 2026

**Quality gate failed. Do not deploy this selector as a compression policy.**
Full context answered 52/64 cases correctly with correct citations; Nomic top3
answered 26/64. Prompt tokens fell 37.49%, but answer accuracy fell 40.625 percentage
points. All 128 calls completed once with valid inner JSON; no retries, downloads,
cloud inference, private data, service changes or production admission.

Protocol was published before inference at `ce83eb6e402c96dad8619625115b225500539ff6`,
tree `aba9ff22ec8cc7e1a1ceab01a62ae6a8da335144`, protocol SHA256
`c23a7efad83d80c3ed8790b20690cf34d88b48b0bda33ab3e6036d6844e8a8f3`.
The frozen protocol, generator, golds, worker and scorer are unchanged. Nine offline
checks passed; independent review preceded launch and independently checked results.
All 541 device/cloud receipt hashes match, including raw responses and attempt logs.
The earlier four-call microgate is unchanged and was not repeated.

| Measure | Full 6 notes | Nomic top 3 notes |
|---|---:|---:|
| Exact complete answers + citations |52/64 (81.25%)|26/64 (40.625%)|
| Inner JSON/schema failures |0|0|
| Provider prompt tokens, sum |37,724|23,582|
| Provider output tokens, sum |5,198|4,600|
| Timed generation blocks, sum |69.529s|61.522s|
| Median timed generation block |1.021s|0.962s|
| Reported model load duration, sum |0.033s|2.208s|

These token counts are measured, not byte estimates. Four Intel Nomic calls cost
30,383 embedding prompt tokens and 4.415s wall time, including all 384 document and 64
query embeddings. This run did not reuse a precomputed document index. Embedding
and generation tokenizers/work differ: do not sum them into a cloud-token savings
claim or ignore indexing cost. All inference was local. Latency includes unequal
cold loading/cache conditions despite paired randomized order; no causal speed or
model-optimality claim follows.

Timed blocks include the HTTP request, subsequent model-residency metadata reads,
receipt fsync and, for embedding blocks, cosine selection work. They are not pure
HTTP latency or provider compute time. Provider nanosecond timing fields are
retained separately in the normalized records; no rerun was used to fix this label.

## Paired quality and uncertainty

Both arms succeeded 23 cases; full-only 29; selected-only 3; neither 9. Observed lost
baseline successes 29/52=55.77%; observed relative net accuracy loss
(29-3)/52=50%. These are different quantities. Both exploratory criteria fail:
baseline one-sided97.5% exact lower bound 69.54% is below 90%; conditional regression
one-sided97.5% upper bound 69.53% exceeds 8%. Simultaneous coverage is at least 95%
only under the declared IID paired-draw model for this synthetic generator.
This is not a calibrated interval for private histories or general human tasks.
The low-powered 64-case design would require at least 63 baseline successes and
zero lost successes to pass; no post-result expansion or relaxed scoring occurred.

## Why it failed

Nomic retained all required notes in 28/64 cases. The frozen CPU lexical control
retained them in 37/64. The lexical arm has no generated answers, so this does not
measure lexical answer accuracy. Both controls show substantial missing support.

In `synthetic-014`, the three top-ranked notes are all artifact records, including
two different-identifier distractors. Required build and runtime notes rank fourth
and sixth. In `synthetic-058`, a distractor offset outranks the required interval,
which ranks fifth. This supports a narrow diagnosis: semantic similarity alone
does not enforce exact identifiers or coverage of every requested field.

There are generator errors too. In `synthetic-049`, the correct interval note
ranks first and survives selection, yet the selected answer substitutes 102 days
for 26 days from a distractor. In `synthetic-029`, selected context succeeds while
full context substitutes a distractor's gain; the selected set excludes that
distractor. Three notes changed together, so no individual-note causal effect was
isolated. Therefore neither missing
evidence nor attention to distracting records alone explains every error.

Independent receipt replay found all 36 cases missing required evidence failed
the selected arm. Of the 28 retaining all support, 26 succeeded and two failed.
Of 29 lost baseline successes, 27 lost supporting evidence and two failed despite
retaining it. Full context's 12 failures comprise eight cases substituting a
similar entity's value and four with correct values but wrong citations. Across
46 omitted required fields, 41 selected responses correctly abstained with JSON
null/null; five returned replacements (four distractor values, one literal string
"null" mistake). Abstaining is preferable to inventing an unsupported answer, but
still fails the requested complete-answer task. This is not a transport/schema
failure, nor evidence establishing a psychological mechanism called attention loss.

Next research should evaluate explicit entity/version constraints and per-field
coverage before semantic ranking, with citation/value validation. That is a
hypothesis for a separately frozen study; these exposed cases must not be reused
as new held-out proof. Identity/consent filtering must precede retrieval and is
not established by exact text matching. No user ownership is inferred here.

## GPU observations and limits

265 NVIDIA samples cover 138.2 s. Observed maxima: 100% utilization, 5,095 MiB allocated,
76 C, 153.44 W; 196 samples have utilization >= 90%. Memory rises from 13 MiB to roughly
5,095 MiB; temperature starts 43 C, median 69 C, final 71 C. The 75 C pre-call stop rule did
not trigger; a 76 C in-flight sample illustrates that sampling before calls does not
preempt thermal transients. No thermal-throttling, fault or power-cause claim is
supported by these observations. No power/driver/service setting was changed.

All 128 generation residency receipts report 5,148,633,988 bytes total and VRAM
allocation and 8192 context. This is backend allocation evidence, not a physical
memory-bandwidth or optimal-efficiency measurement. Intel Nomic backend residency
was checked; Intel hardware utilization was not sampled. Devices remain separate
lanes, not pooled VRAM. The short study does not certify long-duration stability.

`results/measured-results.json` retains all 128 normalized scored outputs and
accounting. `results/receipt-hashes.json` retains 541 raw artifact digests; originals
remain private and verified on workstation/cloud. `results/gpu-curve.csv` strips
host UUID/wall-clock identifiers and retains elapsed hardware samples.
The standalone overview SVG plots observed results without implying admission.

Reproduce CPU analysis with existing SciPy:
`python analyze.py /path/to/verified/results`.
Primary methodology sources remain linked in the frozen README. This result
updates draft PR32 only; canonical engine PR28 and Arc PR34 are unchanged.
