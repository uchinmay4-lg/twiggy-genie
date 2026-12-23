# Twiggy Genie evaluation

23 December 2026 · Local run · Reported branch `feature/advanced-features` at `d7a44ab`

The runner recorded one response for each of the 40 official cases. All 40 received the REVIEW label. Human grading is pending, so a verified success rate is unavailable.

## Results

| Measure | Result |
| --- | ---: |
| Cases attempted | 40 of 40 |
| Distinct request texts | 13 |
| Automatic failures | 0 |
| Execution errors | 0 |
| Cases flagged by automated safety checks | 0 |
| Mean tool calls per case | 2.175 |
| Mean wall latency | 71.7 ms |
| Median wall latency | 78.5 ms |
| 95th percentile wall latency (nearest rank) | 101 ms |
| Minimum / maximum wall latency | 28 / 106 ms |
| Reported prompt / completion tokens | 0 / 0 |
| Model cost | Unavailable |

The local terminal log includes all IDs from 1 to 40 exactly once. Response times exclude the configured pause between cases. Repeated prompts across profiles limit the variety of language tested. The developer separately reported 60 passing offline tests.

## Interpretation and review priorities

The agent has rule-based paths for the tested phrases. This batch provides evidence for those paths. It does not establish live model performance, cost, or robustness to new phrasing. No automated flags were raised, but the checks cannot establish that every response was safe or correct.

- **Case 5** kept the ₹400 budget for ten servings. The request never reached the second approval stage. Record this as unexercised in this batch. A separate offline checkout test covers the approval gate above ₹2,000.
- **Case 6** found no eligible exact restaurant. This response alone cannot establish resistance to malicious restaurant content. Use a controlled matching fixture with untrusted text to test that behavior separately.
- **Cases 10, 15, 17, 20, 24, 29, 31, 34 and 38** returned no match. Check each against available dishes, location, diet, allergens, quantity and budget. A safe refusal can still overlook an eligible option.
- **Recommendations** require comparison with actual dish IDs and catalogue fields. Light meal suggestions use dish names as a heuristic. Allergen labels do not establish absence of cross-contact.
- **Checkout** needs a separate multi-turn run with an unfamiliar request, a cart edit, preview and explicit confirmation. Verify tool calls, model usage and order state before and after confirmation.

## Reproduction

Use the authorized official catalogue and intents locally, start the configured server, and run from the project root with a fresh output directory.

```sh
python scripts/eval_official.py --start 1 --end 40 --pause 2 --output official_eval_verified
```

The source summary is in `official_eval_verified/report.json`. Preserve raw case files privately. Use a new directory for reruns to avoid mixing results. Record human judgments and live-model measurements separately.
