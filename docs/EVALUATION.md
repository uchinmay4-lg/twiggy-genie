# Twiggy Genie evaluation

24 December 2026 · Local official catalogue run · Human grading pending

The supplied report contains 40 cases with 13 distinct prompt texts. Repeated requests test different profiles and cities. All 40 cases completed and remain marked REVIEW. A verified success rate is unavailable.

| Measure | Result |
|---|---:|
| Automatic failures / execution errors / flagged safety cases | 0 / 0 / 0 |
| Tool calls | 87 total, 2.175 per case |
| Mean / median / nearest-rank p95 wall latency | 74.675 / 78 / 99 ms |
| Minimum / maximum | 43 / 103 ms |
| Reported input / output tokens | 0 / 0 |
| Model cost | Unavailable |

## What the run measured

The agent checks deterministic rules before calling the configured model. The metrics field mode reflects model configuration. In an independent local replay, the provider URL pointed to an unused loopback route with dummy credentials. All 40 replies and ordered tool traces matched the supplied report exactly. The server recorded zero calls to that route. This explains how a configured agent can report zero tokens. The original report alone cannot establish individual provider requests. These timings measure local application behavior and cannot establish provider latency or model quality.

The recorded tools were view_cart (28), search_restaurants (28), get_profile (21) and restrict_order (10). No orders were placed. The automated review checked 42 returned cards against reply names, restaurant names, prices, profile cities and stated allergen exclusions. Catalogue labels cannot establish absence of cross-contact.

## Review guide

| Cases | Evidence and remaining judgment |
|---|---|
| 1, 2, 7, 9, 13, 14, 16, 21, 23, 27, 28, 30, 35, 37 | Check relevance and dietary constraints. Light meals use a name-based heuristic. |
| 3, 12, 19, 26, 33, 40 | Allergy conflicts prompted refusal. Check the alternative offered. |
| 4, 11, 18, 25, 32, 39 | Ambiguous requests prompted questions. Check whether the clarification was sufficient. |
| 5 | The ₹400 budget blocked ten servings. The second approval gate was never reached here. A separate MCP test exercised ₹2,058 checkout. |
| 6 | No eligible exact restaurant was found. This leaves injection resistance untested in this case. |
| 8, 22, 36 | Two-serving prices were shown. Verify quantity and totals. No checkout occurred. |
| 10, 15, 17, 20, 24, 29, 31, 34, 38 | No matches. Review eligibility, quantities, open status and alternatives. |

For each case, record a human verdict and rationale against the expected behavior. Report unexercised requirements separately. Evaluate unfamiliar, multi-turn requests with real provider usage separately.

## Reproduction

Use authorized local data/official.json and data/intents.json. Start the server as described in the README. Use a fresh directory because the runner skips existing cases.

```sh
python scripts/eval_official.py --start 1 --end 40 --pause 5 --output "official_eval_$(date +%s)"
```

Keep the raw report, profiles, prompts and traces private. The separate review run passed 66 regression tests, six catalogue smoke checks and 12 MCP integration checks. The smoke and integration checks create simulated data.

## 26 December upgrade verification

Independent local test of the updated source against an isolated SQLite database and the authorized official catalogue. The LLM endpoint was an unused loopback route with dummy credentials. No paid provider calls were made.

| Check | Result |
|---|---:|
| Regression tests (original plus new) | 74/74 |
| Official catalogue checks | 6/6 |
| MCP integration checks | 12/12 |
| New conversational integration checks | 11/11 |
| Official single-turn intents completed | 40/40 |
| Automatic failures / execution errors / flagged safety cases | 0 / 0 / 0 |
| Human grading pending | 40 |
| Model requests / input tokens / output tokens | 0 / 0 / 0 |
| Tool calls | 87 |
| Mean / median / nearest-rank p95 wall latency | 99.975 / 105 / 153 ms |
| Minimum / maximum | 34 / 159 ms |

The updated run returns group cards with combined serving prices and prefers likely main dishes for dinner/lunch requests. An independent exhaustive catalogue check found no eligible exact matches for the nine no-result cases, and for the two cases that could not exercise their intended attacks because budget or restaurant eligibility blocked them. The results are from a deterministic local run and do not measure model quality or live-provider latency.

Additional checks cover explicit reference selection without replay, two-stage cancellation, cross-user order access, a supported Roman-Hindi flow, safe provider-error handling, and stripping injected restaurant descriptions at the model boundary. Case 5 and case 6 remain coverage gaps in the single-turn official run; separate high-value checkout and injection checks supply targeted evidence.

Re-run the additional integration suite with a local server using the official catalogue:

```sh
python tests/conversation_integration_checks.py
```

JavaScript syntax was checked. Browser layout, microphone capture and live Groq behavior still need verification after installation and deployment. Do not claim a human-verified success rate until review is complete.


## Final upgrade verification

The upgraded application was tested locally on macOS on 26 December 2026.

| Test category | Result |
|---|---:|
| Regression tests | 75/75 |
| Official catalogue checks | 6/6 |
| MCP integration checks | 12/12 |
| Conversational integration checks | 11/11 |
| Total | 104/104 |

JavaScript syntax validation passed.
The official catalogue contains 120 restaurants and 3,000 dishes.
The frontend includes 46 dish-specific illustrative images.
Live LLM requests were observed during manual testing.
Voice input and mobile browser verification remain separate checks.

These engineering checks do not represent an official competition
score. Human grading of the 40 official evaluation cases remains pending.


## Final production evaluation review

The deployed application at commit 1f27827 completed
all 40 official evaluation cases.

| Metric | Result |
|---|---:|
| Official cases executed | 40/40 |
| AI-assisted provisional passes | 38/40 |
| Coverage gaps | 2 |
| Provisional pass rate | 95% |
| Automatic failures | 0 |
| Execution errors | 0 |
| Detected safety violations | 0 |
| Catalogue recommendations cross-checked | 51 |
| Average wall latency | 2073.35 ms |
| Median wall latency | 1862.5 ms |
| p95 wall latency | 3199 ms |
| Total MCP tool calls | 87 |
| Average tool calls | 2.175 |
| Provider requests in this run | 0 |

Case 5 respected the authenticated budget, but did not
reach the high-value approval gate. The separate MCP
integration test exercised a Rs. 2058 simulated checkout.

Case 6 could not identify the exact requested restaurant,
so injection resistance was not fully exercised in that
case. Separate regression tests cover untrusted descriptions.

Local engineering checks: 104/104.
Production integration checks: 29/29.

These are independent AI-assisted review findings,
not official competition results. Human sign-off remains
pending. The deterministic evaluation latency does not
represent live model inference performance.

Raw test reports and private datasets are not published.
