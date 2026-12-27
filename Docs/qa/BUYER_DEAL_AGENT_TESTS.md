# Buyer Deal Agent QA cases

Issue #195. Run these against the integrated release candidate after the buyer agent is available. Test data should distinguish published listings (buyable) from market-price records (reference only).

| ID | Scenario | Steps | Expected result | Priority |
|---|---|---|---|---|
| TC-BUY-01 | Broker-style buyer intake | Start the buyer assistant and describe an item in one free-text message, including preferences in mixed order. | Agent acknowledges known details and asks only for missing, decision-relevant details. It collects a min/max budget, must-haves, acceptable condition, city/distance, and urgency without repeating known facts. | P0 |
| TC-BUY-02 | Rank published listings as deals | Seed the test DB with several published exact/near matches at different prices, conditions, and distances. Provide a matching buyer request. | Results contain only real published listing IDs and rank by value against market estimate, condition, and distance. Reasons cite evidence, such as a below-market price for stated age/condition. | P0 |
| TC-BUY-03 | Label KB/web prices as market references | Arrange for few published matches and at least one market-price KB/web record. Ask for the same item. | Market data appears in a clearly labeled “market reference” section, never as a buyable listing or clickable seller contact. Sources and observed dates are visible. | P0 |
| TC-BUY-04 | Refine cheaper | Receive results, then say “cheaper” or set a lower maximum budget. | Updated results satisfy the new budget, retain other must-haves, and explain any change in ranking. | P1 |
| TC-BUY-05 | Refine location | Receive results, then say “only Mumbai” or specify a distance. | Updated buyable listings satisfy city/distance constraints. Out-of-area market references remain clearly separated. | P1 |
| TC-BUY-06 | Save a deal | Save a returned listing and reload/reopen saved deals. | The saved item is a real published listing owned by the correct user and remains available after reload. | P1 |
| TC-BUY-07 | Contact seller under consent rules | Open a result with consented contact, then one without consent. Test logged-out and logged-in buyer states. | Contact is available only to logged-in buyers through the rate-limited reveal action and only when the seller consented. | P0 |
| TC-BUY-08 | Never invent a listing or price | Ask for a rare item with no published or market matches; inspect IDs, source links, and claims. | Agent says no matching buyable listings or price evidence were found. Every listing ID and market figure maps to retrieved records/sources. | P0 |
| TC-BUY-09 | Reject draft/private inventory | Create an unpublished draft that exactly matches the request. Search as the buyer and inspect response and ranking inputs. | Draft is absent from results, explanations, and deal ranking. Only published exact-match listings may be used as buyable inventory. | P0 |
| TC-BUY-10 | Isolate buyer conversations | User A creates a buyer conversation. User B requests, resumes, and saves using its identifiers. | User B cannot read or change User A's conversation or saved deal state. | P0 |

