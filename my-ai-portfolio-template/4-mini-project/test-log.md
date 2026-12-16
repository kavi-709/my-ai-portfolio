# Test Log

**Execution status:** Not run. The project owner explicitly requested that no
applications or tests be run during implementation. These are planned inputs,
not passing test results. Run them locally before deployment and replace each
status with PASS or FAIL and observed evidence.

| # | Input / scenario | Expected result | Status |
|---|---|---|---|
| 1 | Bundled `data/campaigns.csv` | Loads, previews, and displays campaign/channel KPIs | NOT RUN |
| 2 | Valid CSV with required columns and two campaigns | Loads and computes all four KPIs | NOT RUN |
| 3 | Header-only CSV | Clear empty-file message; no app traceback | NOT RUN |
| 4 | CSV missing `conversions` | Error names the missing required column | NOT RUN |
| 5 | Non-CSV file renamed with `.csv` | Clear parse/validation error | NOT RUN |
| 6 | Campaign with zero clicks and positive impressions | CTR is computed; conversion rate and CPC are missing, not infinite | NOT RUN |
| 7 | Campaign with spend but zero impressions | CTR is missing, not infinite; spend and other valid KPIs remain available | NOT RUN |
| 8 | Negative spend or count | Clear validation error | NOT RUN |
| 9 | Nonnumeric spend/count value | Clear validation error | NOT RUN |
| 10 | Missing Groq API key | UI explains how to configure the key; no request is sent | NOT RUN |
| 11 | Groq unavailable / API error | Clear error shown in the UI | NOT RUN |
| 12 | Malformed AI response or summary over 200 words | Invalid response is rejected with a clear UI message | NOT RUN |

## Prompt change and re-test

**Status:** Not performed. No baseline or revised prompt evaluation was run,
because tests were explicitly not to be run. The initial prompt is
`prompts/review_report.md`; a prompt improvement cannot honestly be claimed
without running and comparing the same inputs against both prompt versions.
