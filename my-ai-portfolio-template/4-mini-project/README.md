# Campaign Performance Review

A Streamlit dashboard for exploring campaign performance from a CSV. Pandas
validates the input, computes campaign and channel KPIs, and prepares a limited
set of evidence for an optional Groq-powered narrative review.

## Problem and dataset source

Marketing teams need a quick way to compare campaign efficiency without
delegating arithmetic to an AI model. The bundled `data/campaigns.csv` is the
campaign sample supplied with this project. Its provenance and whether it is
synthetic have not been independently verified. Do not upload personal,
confidential, or otherwise sensitive campaign data.

Required CSV columns: `campaign_id`, `channel`, `spend`, `impressions`,
`clicks`, and `conversions`. An optional `start_date` or other columns are
preserved in the preview but are not used in KPI calculations or sent to the
model.

## KPI definitions

- CTR (%) = 100 × clicks / impressions
- Conversion rate (%) = 100 × conversions / clicks
- Cost per click = spend / clicks
- Cost per conversion = spend / conversions

All calculations, channel aggregates, and channel filters are performed with
pandas. A zero denominator results in a missing KPI, not infinity or a fabricated
zero. The campaign KPI table is sorted by cost per conversion, with missing
values last.

### Three manual KPI checks

For sample row `CMP0001` (spend 11,556; impressions 396,786; clicks 14,533;
conversions 696):

1. CTR = 14,533 / 396,786 = **3.6627%** (rounded to four decimal places).
2. Conversion rate = 696 / 14,533 = **4.7891%** (rounded to four decimal places).
3. Cost per conversion = 11,556 / 696 = **16.6034** (rounded to four decimal
   places, in the same currency units as `spend`).

These are hand calculations of the formulas above, not results from a test run.

## AI workflow and prompts

1. The dashboard computes KPIs and channel aggregates locally with pandas.
2. On request, the app sends only precomputed channel aggregates and up to three
   best and three worst campaigns by cost per conversion to the Groq API. It
   does not send the complete CSV.
3. Groq is asked for an executive summary (at most 200 words), grounded budget
   shift suggestions, and exactly five review slides. App-side validation
   rejects invalid JSON, wrong output shapes, overlong summaries, and
   recommendations that use channels outside the supplied selection.
4. AI recommendations are labeled suggestions, not guarantees. No model output
   changes campaign budgets or data.

The complete system prompt is in [`prompts/review_report.md`](prompts/review_report.md).
The model used is **`openai/gpt-oss-20b`** via Groq.

## Setup

Requires Python 3.9 or later.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `GROQ_API_KEY` in `.env` for local use, or in Streamlit Community Cloud
**App settings → Secrets**:

```toml
GROQ_API_KEY = "your-key"
```

Never commit `.env` or a real API key. The app can display the sample KPIs
without a key; a key is required only for generating AI output.

To run locally:

```powershell
streamlit run app.py
```

## Tests and improvement

See [`test-log.md`](test-log.md) for the planned input cases and execution
status. Tests and the app were **not run** during this implementation, as
requested. Consequently, no test results or prompt improvement are claimed.
The requested baseline/prompt-change/re-test comparison remains to be completed
by the project owner.

## Responsible AI checks

- Do not upload real personal or confidential data.
- Pandas, not the LLM, computes every count, total, average, KPI, and filter.
- Prompt payloads are restricted to necessary precomputed summaries and a
  small set of campaign rows.
- AI output is checked for required shape, summary length, and valid channels.
- Recommendations are suggestions, not guarantees; humans should consider
  context not represented in the CSV.
- A model response may still be incomplete or misleading; verify it against the
  displayed pandas tables before acting.

## Deployment

Live Streamlit Community Cloud link: **Not deployed yet.** Deploy this
repository and add `GROQ_API_KEY` using the app's Secrets settings; do not put
the key in source code.

## Submission files

- `app.py` — Streamlit application
- `requirements.txt` — Python dependencies
- `data/campaigns.csv` — bundled campaign sample
- `prompts/` — model prompt
- `.env.example` — placeholder only, no secret
- `.gitignore` — excludes local keys and virtual environments
- `test-log.md` — planned test cases and honest execution status
