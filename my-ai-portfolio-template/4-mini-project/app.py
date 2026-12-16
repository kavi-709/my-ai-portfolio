import json
import math
import os
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import APIError, Groq
from streamlit.errors import StreamlitSecretNotFoundError


ROOT = Path(__file__).resolve().parent
REQUIRED_COLUMNS = {
    "campaign_id",
    "channel",
    "spend",
    "impressions",
    "clicks",
    "conversions",
}
COUNT_COLUMNS = ["impressions", "clicks", "conversions"]
MODEL_NAME = "openai/gpt-oss-20b"

load_dotenv(ROOT / ".env")

st.set_page_config(page_title="Campaign Performance Review", page_icon="📊", layout="wide")


def load_campaigns(uploaded_file):
    try:
        frame = pd.read_csv(uploaded_file)
    except (pd.errors.ParserError, UnicodeDecodeError, ValueError) as error:
        raise ValueError(f"Could not read this CSV: {error}") from error

    frame.columns = frame.columns.str.strip().str.lower()
    if not frame.columns.is_unique:
        raise ValueError("The CSV contains duplicate column names after normalization.")
    missing_columns = sorted(REQUIRED_COLUMNS - set(frame.columns))
    if missing_columns:
        raise ValueError(
            "This CSV is missing required columns: " + ", ".join(missing_columns)
        )
    if frame.empty:
        raise ValueError("The CSV has headers but no campaign rows.")

    frame = frame.copy()
    frame["campaign_id"] = frame["campaign_id"].astype("string").str.strip()
    frame["channel"] = frame["channel"].astype("string").str.strip()
    if frame["campaign_id"].isna().any() or frame["campaign_id"].eq("").any():
        raise ValueError("Every row must have a campaign_id.")
    if frame["channel"].isna().any() or frame["channel"].eq("").any():
        raise ValueError("Every row must have a channel.")

    for column in ["spend"] + COUNT_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
        if frame[column].isna().any() or not frame[column].map(math.isfinite).all():
            raise ValueError(f"Column '{column}' must contain only finite numbers.")
        if frame[column].lt(0).any():
            raise ValueError(f"Column '{column}' cannot contain negative values.")
        if column in COUNT_COLUMNS and frame[column].mod(1).ne(0).any():
            raise ValueError(f"Column '{column}' must contain whole numbers.")

    return frame


def add_kpis(frame):
    result = frame.copy()
    result["ctr"] = (100 * result["clicks"] / result["impressions"]).where(
        result["impressions"].ne(0)
    )
    result["conversion_rate"] = (100 * result["conversions"] / result["clicks"]).where(
        result["clicks"].ne(0)
    )
    result["cost_per_click"] = (result["spend"] / result["clicks"]).where(
        result["clicks"].ne(0)
    )
    result["cost_per_conversion"] = (
        result["spend"] / result["conversions"]
    ).where(result["conversions"].ne(0))
    return result


def channel_summary(frame):
    summary = frame.groupby("channel", as_index=False).agg(
        campaigns=("campaign_id", "count"),
        spend=("spend", "sum"),
        impressions=("impressions", "sum"),
        clicks=("clicks", "sum"),
        conversions=("conversions", "sum"),
    )
    summary["ctr"] = (100 * summary["clicks"] / summary["impressions"]).where(
        summary["impressions"].ne(0)
    )
    summary["conversion_rate"] = (
        100 * summary["conversions"] / summary["clicks"]
    ).where(
        summary["clicks"].ne(0)
    )
    summary["cost_per_click"] = (summary["spend"] / summary["clicks"]).where(
        summary["clicks"].ne(0)
    )
    summary["cost_per_conversion"] = (
        summary["spend"] / summary["conversions"]
    ).where(summary["conversions"].ne(0))
    return summary.sort_values("cost_per_conversion", na_position="last")


def get_api_key():
    try:
        secret_key = st.secrets.get("GROQ_API_KEY")
    except (FileNotFoundError, StreamlitSecretNotFoundError):
        secret_key = None
    return secret_key or os.getenv("GROQ_API_KEY")


def build_ai_payload(kpis, channels):
    valid_costs = kpis.dropna(subset=["cost_per_conversion"])
    best = valid_costs.nsmallest(3, "cost_per_conversion")
    worst = valid_costs.nlargest(3, "cost_per_conversion")

    campaign_columns = [
        "campaign_id",
        "channel",
        "spend",
        "impressions",
        "clicks",
        "conversions",
        "ctr",
        "conversion_rate",
        "cost_per_click",
        "cost_per_conversion",
    ]
    channel_columns = [
        "channel",
        "campaigns",
        "spend",
        "impressions",
        "clicks",
        "conversions",
        "ctr",
        "conversion_rate",
        "cost_per_click",
        "cost_per_conversion",
    ]
    return {
        "best_campaigns_by_cost_per_conversion": best[campaign_columns].to_dict(
            orient="records"
        ),
        "worst_campaigns_by_cost_per_conversion": worst[campaign_columns].to_dict(
            orient="records"
        ),
        "campaigns_without_conversions": int(kpis["conversions"].eq(0).sum()),
        "channels": channels[channel_columns].to_dict(orient="records"),
    }


def validate_ai_result(result, known_channels):
    if not isinstance(result, dict):
        raise ValueError("The AI response must be a JSON object.")
    if set(result) != {
        "executive_summary",
        "budget_recommendations",
        "slide_outline",
    }:
        raise ValueError("The AI response has an unexpected output structure.")

    summary = result.get("executive_summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("The AI response did not include an executive summary.")
    if len(summary.split()) > 200:
        raise ValueError("The AI executive summary exceeded the 200-word limit.")

    recommendations = result.get("budget_recommendations")
    if not isinstance(recommendations, list):
        raise ValueError("The AI response did not include a recommendation list.")
    for item in recommendations:
        if not isinstance(item, dict):
            raise ValueError("A budget recommendation has an invalid format.")
        required_text = ("from_channel", "to_channel", "suggestion", "reason")
        if any(
            not isinstance(item.get(key), str) or not item[key].strip()
            for key in required_text
        ):
            raise ValueError("A budget recommendation is missing required text.")
        if (
            item["from_channel"] not in known_channels
            or item["to_channel"] not in known_channels
            or item["from_channel"] == item["to_channel"]
        ):
            raise ValueError("A budget recommendation references an invalid channel.")

    slides = result.get("slide_outline")
    if not isinstance(slides, list) or len(slides) != 5:
        raise ValueError("The AI response must contain exactly five slides.")
    for slide in slides:
        if (
            not isinstance(slide, dict)
            or not isinstance(slide.get("title"), str)
            or not slide["title"].strip()
            or not isinstance(slide.get("bullets"), list)
            or not slide["bullets"]
            or any(
                not isinstance(bullet, str) or not bullet.strip()
                for bullet in slide["bullets"]
            )
        ):
            raise ValueError("A slide is missing a title or valid bullet points.")

    return {
        "executive_summary": summary.strip(),
        "budget_recommendations": recommendations,
        "slide_outline": slides,
    }


def generate_review(payload, api_key):
    prompt_path = ROOT / "prompts" / "review_report.md"
    try:
        system_prompt = prompt_path.read_text(encoding="utf-8")
    except OSError as error:
        raise ValueError(f"Could not load the AI prompt: {error}") from error

    client = Groq(api_key=api_key)
    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": json.dumps(payload, ensure_ascii=False, allow_nan=False),
                },
            ],
            temperature=0.2,
            max_tokens=1800,
            response_format={"type": "json_object"},
        )
    except APIError as error:
        raise RuntimeError(f"Groq API request failed: {error}") from error

    content = response.choices[0].message.content if response.choices else None
    if not content or not content.strip():
        raise ValueError("Groq returned an empty response. Please try again.")
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as error:
        raise ValueError("Groq returned invalid JSON. Please try again.") from error
    known_channels = {channel["channel"] for channel in payload["channels"]}
    return validate_ai_result(parsed, known_channels)


def render_markdown_review(ai_review, campaigns, channels):
    report_lines = [
        "# Campaign Performance Review",
        "",
        "## Executive summary",
        ai_review["executive_summary"],
        "",
        "## Budget-shift suggestions",
        "",
        "**These are suggestions, not guarantees. Validate against business goals and audience context before changing spend.**",
        "",
    ]
    recommendations = ai_review["budget_recommendations"]
    if recommendations:
        for item in recommendations:
            report_lines.extend(
                [
                    f"- **{item['from_channel']} → {item['to_channel']}** — "
                    f"{item['suggestion']} Reason: {item['reason']}",
                ]
            )
    else:
        report_lines.append("- No budget-shift suggestions were returned.")

    report_lines.extend(
        [
            "",
            "## Campaign KPIs (sorted by cost per conversion)",
            "",
            campaigns.to_markdown(index=False, floatfmt=".4f"),
            "",
            "## Channel KPIs",
            "",
            channels.to_markdown(index=False, floatfmt=".4f"),
            "",
            f"_AI model: `{MODEL_NAME}`. KPIs and aggregates are computed in pandas._",
        ]
    )

    slide_lines = ["# Campaign Review Meeting — 5-Slide Outline", ""]
    for index, slide in enumerate(ai_review["slide_outline"], start=1):
        slide_lines.append(f"## Slide {index}: {slide['title']}")
        slide_lines.extend(f"- {bullet}" for bullet in slide["bullets"])
        slide_lines.append("")
    slide_lines.append(
        f"_AI model: `{MODEL_NAME}`. Treat recommendations as suggestions, not guarantees._"
    )
    return "\n".join(report_lines), "\n".join(slide_lines)


st.title("Campaign Performance Review")
st.caption(
    "Upload a campaign CSV for pandas-calculated KPIs, channel charts, and an optional "
    "Groq-powered review. Do not upload personal or confidential data."
)

uploaded_file = st.file_uploader("Upload campaign CSV", type=["csv"])
if uploaded_file is None:
    sample_path = ROOT / "data" / "campaigns.csv"
    if sample_path.exists():
        st.info("Upload your CSV, or choose the bundled sample below to preview the workflow.")
        if st.button("Use bundled sample CSV"):
            st.session_state["use_sample"] = True
    if not st.session_state.get("use_sample", False):
        st.stop()
    try:
        source_frame = load_campaigns(sample_path)
    except (OSError, ValueError) as error:
        st.error(f"Could not load the bundled sample: {error}")
        st.stop()
else:
    st.session_state["use_sample"] = False
    try:
        source_frame = load_campaigns(uploaded_file)
    except ValueError as error:
        st.error(f"Invalid CSV: {error}")
        st.stop()

st.subheader("Data preview")
st.dataframe(source_frame, use_container_width=True, hide_index=True)

all_channels = sorted(source_frame["channel"].unique().tolist())
selected_channels = st.multiselect(
    "Filter channels",
    options=all_channels,
    default=all_channels,
    help="KPI tables, charts, and AI context use only the selected channels.",
)
filtered = source_frame[source_frame["channel"].isin(selected_channels)].copy()
if filtered.empty:
    st.warning("Select at least one channel to view campaign results.")
    st.stop()

campaign_kpis = add_kpis(filtered)
channel_kpis = channel_summary(filtered)

st.subheader("Campaign KPIs")
sorted_campaigns = campaign_kpis.sort_values(
    "cost_per_conversion", na_position="last"
)[
    [
        "campaign_id",
        "channel",
        "spend",
        "impressions",
        "clicks",
        "conversions",
        "ctr",
        "conversion_rate",
        "cost_per_click",
        "cost_per_conversion",
    ]
]
st.dataframe(
    sorted_campaigns,
    use_container_width=True,
    hide_index=True,
    column_config={
        "ctr": st.column_config.NumberColumn("CTR", format="%.2f%%"),
        "conversion_rate": st.column_config.NumberColumn(
            "Conversion rate", format="%.2f%%"
        ),
        "cost_per_click": st.column_config.NumberColumn("Cost per click", format="%.2f"),
        "cost_per_conversion": st.column_config.NumberColumn(
            "Cost per conversion", format="%.2f"
        ),
    },
)
st.caption("Rates are percentages; zero denominators are shown as missing (—).")

st.subheader("Channel charts")
chart_left, chart_middle, chart_right = st.columns(3)
with chart_left:
    st.caption("Spend by channel")
    st.bar_chart(channel_kpis.set_index("channel")[["spend"]])
with chart_middle:
    st.caption("Conversions by channel")
    st.bar_chart(channel_kpis.set_index("channel")[["conversions"]])
with chart_right:
    st.caption("Cost per conversion by channel")
    st.bar_chart(channel_kpis.set_index("channel")[["cost_per_conversion"]])

st.subheader("Channel KPI table")
st.dataframe(
    channel_kpis,
    use_container_width=True,
    hide_index=True,
    column_config={
        "ctr": st.column_config.NumberColumn("CTR", format="%.2f%%"),
        "conversion_rate": st.column_config.NumberColumn(
            "Conversion rate", format="%.2f%%"
        ),
        "cost_per_click": st.column_config.NumberColumn("Cost per click", format="%.2f"),
        "cost_per_conversion": st.column_config.NumberColumn(
            "Cost per conversion", format="%.2f"
        ),
    },
)

st.subheader("AI review (optional)")
st.caption(
    f"Model: `{MODEL_NAME}`. Only selected-channel aggregates and up to three best/worst "
    "campaign rows by cost per conversion are sent to Groq."
)
if st.button("Generate AI review", type="primary"):
    api_key = get_api_key()
    if not api_key:
        st.error(
            "Groq API key not found. Add GROQ_API_KEY to Streamlit secrets or your local .env file."
        )
    else:
        payload = build_ai_payload(campaign_kpis, channel_kpis)
        with st.spinner("Generating a grounded review with Groq..."):
            try:
                st.session_state["ai_review"] = generate_review(payload, api_key)
                st.session_state.pop("ai_review_error", None)
            except (RuntimeError, ValueError) as error:
                st.session_state.pop("ai_review", None)
                st.session_state["ai_review_error"] = str(error)

if st.session_state.get("ai_review_error"):
    st.error(st.session_state["ai_review_error"])

ai_review = st.session_state.get("ai_review")
if ai_review:
    st.markdown("### Executive summary")
    st.write(ai_review["executive_summary"])

    st.markdown("### Budget-shift suggestions")
    st.warning(
        "These AI-generated recommendations are suggestions, not guarantees. "
        "Review business context before changing budgets."
    )
    if ai_review["budget_recommendations"]:
        for item in ai_review["budget_recommendations"]:
            st.markdown(
                f"**{item['from_channel']} → {item['to_channel']}**  \n"
                f"{item['suggestion']}  \nReason: {item['reason']}"
            )
    else:
        st.info("The AI did not return a budget-shift suggestion for this selection.")

    st.markdown("### 5-slide review outline")
    for number, slide in enumerate(ai_review["slide_outline"], start=1):
        st.markdown(f"**Slide {number}: {slide['title']}**")
        for bullet in slide["bullets"]:
            st.markdown(f"- {bullet}")

    report_markdown, outline_markdown = render_markdown_review(
        ai_review,
        sorted_campaigns,
        channel_kpis,
    )
    download_left, download_right = st.columns(2)
    with download_left:
        st.download_button(
            "Download full report (Markdown)",
            data=report_markdown,
            file_name="campaign-performance-report.md",
            mime="text/markdown",
        )
    with download_right:
        st.download_button(
            "Download slide outline (Markdown)",
            data=outline_markdown,
            file_name="campaign-review-slides.md",
            mime="text/markdown",
        )
