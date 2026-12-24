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
