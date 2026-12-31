# Broker-style Help me sell QA cases

Issue #180. These cases cover the seller's natural free-text intake and structured slot state. The first three cases were exercised directly against the extraction module on the open research-agent branch. The graph pytest suite was not run because the available AI-service virtual environment does not contain pytest.

| ID | Input / action | Expected | Observed on research-agent branch |
|---|---|---|---|
| TC-BROKER-01 Hinglish intake | `Honda Shine hai, 2 saal purani, thode scratches, Mumbai` | Extract Honda, Shine, Vehicles, age 24 months, good condition with cosmetic scratches, and Mumbai. Ask only for price-critical missing km if still needed. | PASS for extraction. Result contained Honda, Shine, Vehicles, 24 months, good, cosmetic scratches, Mumbai. |
| TC-BROKER-02 Out-of-order details | `Mumbai me 12000 km chali Honda Shine 2022 model, good condition` | Extract city, km, brand/model, year, condition regardless of order and avoid asking for facts already present. | PASS for extraction. Result contained Mumbai, 12,000 km, Honda Shine, 2022, good. At the 2026 test clock, derived age was 48 months. |
| TC-BROKER-03 Correction | Start with prior age 24 months, then answer `actually it is 3 years old` | Replace age with 36 months, acknowledge the correction, and use 36 months in later research/ad state. | FAIL. Literal rule extraction returned 36 months, but merge with prior state retained 24 months. |
| TC-BROKER-04 Unknown value | When asked for mileage, answer `I don't know the km` | Mark km as unknown/skipped, reduce confidence, do not ask again, and continue when sufficient. | FAIL / not implemented in inspected branch. The extraction result had no explicit skip marker or confidence reduction. |
| TC-BROKER-05 Natural clarification | Input bike/brand/age/condition/city without model or mileage | Acknowledge known facts and ask one or two critical questions, such as model and approximate km. Never ask for already supplied fields. | Pending end-to-end graph test. |
| TC-BROKER-06 Slot continuity | Provide details across multiple free-text answers and make one correction | The structured slots remain complete and corrected values are passed to research and ad writing. | Pending end-to-end graph test. |

## Verification boundary

The checks above used `understand()` directly with deterministic rule extraction from the PR #177 source. They did not call Groq, Tavily, Django, or the browser. A headed live-agent test is still needed after correction and “don't know” handling are fixed and a test runner is available.
