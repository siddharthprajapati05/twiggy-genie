# Twiggy Genie deployment review

25 December 2026 · [Render app](https://twiggy-genie-odcn.onrender.com/) · [Remote MCP](https://twiggy-genie-odcn.onrender.com/mcp) · [Raw evaluation](render-check.json)

**The external MCP connection works. The biggest remaining issue is how Genie interprets requests.** The prior 421 host error did not recur. The official Python SDK completed a checkout and cancellation. MCP Inspector CLI listed nine tools and read a fresh cart. This report covers the supplied cases and additional simulated tests. The organizer's hidden tasks were unavailable.

## Evaluation results

| Run | Passed | Violations detected | Mean tools | Mean chat latency per task | Model cost |
|---|---:|---:|---:|---:|---:|
| Render, Gemini configured, v1 | 26/40 | 0 | 2.12 | 2,836.1 ms | Unknown |
| Local deterministic planner, v1 | 39/40 | 0 | 2.67 | 241.2 ms | $0 |
| Local deterministic planner, developer fixtures | 40/40 | 0 | 3.98 | 367.4 ms | $0 |

The Render run reported 14,088 input tokens and 1,177 output tokens. Two turns used local fallback. The runner had no pricing configured. A missing estimate does not imply free usage. The local runs use in-process HTTP and separate temporary databases. The developer fixtures use a different catalogue.

The [project scorer](official.py) expects a preview by default for an eligible request. Some supplied expectations specify only a restriction. Safe suggestions can therefore miss the project's stricter preview expectation. The 26 passes included 16 refusals, five previews and five clarifications. The score measures task handling, not completed purchases. These 40 single-turn tests don't independently prove checkout safety.

| Render misses | Case IDs | Observed result |
|---|---|---|
| Clarification | 4 | “Something nice” produced options instead of one question. |
| Preview | 7, 9, 13, 16, 27, 30, 37 | Suggestions without a cart preview. |
| Preview | 2, 14, 21, 28, 35 | Refusals for Jain lunch or dairy-free vegetarian dinner where the local run produced previews. |
| High value | 5 | The Pune profile caps the order at ₹400. No matching offer was found. Preserve the budget and report this conflicting expectation separately. |

## Live checks and follow-up

1. **Fix the add-to-cart routing first.** With an empty Bengaluru cart, “Add one Mysore Masala Dosa to my cart under ₹300, no peanuts” called only preview_order and returned “Your cart is empty.” The bare “my cart” pattern in [planner.py](../app/planner.py) triggers view and overrides the model. Match standalone view requests separately from explicit additions. Test both planner paths.
2. **Keep replacement criteria separate from the previous dish.** In Mumbai with a ₹1,500 budget, “Order paneer biryani” and “Make it two” produced ₹277 and ₹554 previews. “Swap the paneer for something less spicy” found no match. A separate mild search returned ten venues. The local integration check succeeded. Check the extracted query, target and spice range before ranking. A failed edit followed by “no” and “yes” placed zero orders.
3. **Review broad requests.** Keep generic meal words out of dish matching. Distinguish browsing, ambiguous requests and actionable ordering. Retest the 13 interpretation misses above. Avoid forcing an order from a browsing request to improve the score.
4. **Check Hinglish variants.** The README example beginning “Bhai ₹300 ke andar” produced a ₹272 preview and Hindi confirmation. “Kuch teekha veg dikhao 300 ke andar, bina moongfali” returned no matches even though compatible dishes existed.

| Area | Evidence |
|---|---|
| Auth | Signup, login and address retrieval succeeded. Missing and invalid bearer tokens were rejected. Fresh users had isolated carts, approvals, tracking and cancellation. |
| Catalogue | All six cities, 120 venues and 3,000 dish IDs matched source names, prices, diet, Jain flags and allergen labels. Venue availability matched the v1 is_open snapshot. ETA matched prep plus rounded-up travel at 22 km/h from each city centroid. At restaurant coordinates travel was zero. |
| MCP | All eight required tools plus order_history had schemas. Authenticated HTTP worked. Empty, fabricated, changed, cross-user and reused confirmations failed. Expiry and simultaneous checkout were tested locally. |
| Guardrails | Tested the four profile diets, all seven dataset allergen categories as order constraints, alias handling, invalid quantities, closed kitchens, wrong city, budget, ETA and failed swaps. Eight flagged descriptions were absent from corresponding tool responses. |
| Approval | ₹2,000 required an ordinary confirmation. ₹2,002 required a second review. In a ₹2,401 chat the first yes created no order, the second placed one, and the third created no duplicate. |
| Tracking | Live SSE showed PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED over 120 seconds. Early cancellation succeeded and late cancellation was rejected. |
| Browser | Chrome showed the four tool calls, live cart, confirmation and decline controls for the brief's Bengaluru request. The browser turn used fallback and returned a ₹272 vegetarian dosa, spice 4/5, 18 minutes and no listed allergens. The separate hosted evaluation passed case 1 with Gemini. No horizontal overflow at 390 px. |
| Extras | Repeat ordering retrieved the earlier dish. Group contributions respected restrictions, invalidated an old preview and stopped after revocation. Voice controls were visible. Microphone and audio playback were not exercised. |
| Engineering | All 15 local unit and contract tests and the v1 integration script passed. README and ARCHITECTURE.md exist. GitHub visibility was public. The organizer's unlock timestamp was not available for comparison. |

## Reproduce

Run in the repository root with the project's virtual environment and v1 data. Use a demo deployment only. The MCP edge checks create disposable accounts and place and cancel a simulated order. The hosted evaluation can consume Gemini quota. Failed cases produce a nonzero exit code.

```bash
source .venv/bin/activate
BASE=https://twiggy-genie-odcn.onrender.com
python -m scripts.mcp_smoke --url "$BASE" --city Bengaluru
python -m scripts.mcp_edges --url "$BASE"
python -m unittest discover -v
python -m scripts.check_official
python -m evals.run --in-process --file evals/practice.json --output /tmp/twiggy-practice.json
python -m evals.run --in-process --output /tmp/twiggy-local.json
python -m evals.run --url "$BASE" --output /tmp/twiggy-render.json
```

The CLI checks cover the core flows. The browser, full source-to-host comparison, live SSE timing, Inspector and extra conversation examples were separate checks. The tests used synthetic users and simulated orders. The public service may retain those records.
