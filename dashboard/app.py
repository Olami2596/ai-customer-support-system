"""NexaFlow editorial-style support administration dashboard."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.api_client import DashboardAPIClient, DashboardAPIError
from dashboard.styles import CUSTOM_CSS

# ---------------------------------------------------------------------
# Page configuration and visual styling
# ---------------------------------------------------------------------

st.set_page_config(
    page_title="NexaFlow | Support Operations",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------


def previous_week_monday(today: date | None = None) -> date:
    """Return the Monday of the previous completed week."""
    current = today or date.today()
    this_monday = current - timedelta(days=current.weekday())
    return this_monday - timedelta(days=7)


def format_number(value: Any) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "—"


def format_percentage(value: Any) -> str:
    try:
        return f"{float(value):.1f}%"
    except (TypeError, ValueError):
        return "—"


def format_rating(value: Any) -> str:
    if value is None:
        return "—"

    try:
        return f"{float(value):.2f} / 5"
    except (TypeError, ValueError):
        return "—"


def section_heading(eyebrow: str, heading: str, description: str = "") -> None:
    st.markdown(
        f"""
        <div class="eyebrow">{eyebrow}</div>
        <h1>{heading}</h1>
        """,
        unsafe_allow_html=True,
    )

    if description:
        st.markdown(
            f'<p class="subtle">{description}</p>',
            unsafe_allow_html=True,
        )


def metric_card(
    label: str,
    value: str,
    footnote: str = "",
) -> None:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">{label}</div>
            <div class="metric-value">{value}</div>
            <div class="metric-foot">{footnote}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def empty_state(message: str) -> None:
    st.info(message)


def breakdown_dataframe(items: list[dict[str, Any]]) -> pd.DataFrame:
    """Convert a report breakdown into a display-friendly dataframe."""
    if not items:
        return pd.DataFrame(columns=["Issue", "Count", "Share"])

    return pd.DataFrame(
        [
            {
                "Issue": item.get("name", "Unspecified"),
                "Count": item.get("count", 0),
                "Share": item.get("percentage", 0),
            }
            for item in items
        ]
    )


def make_chart_layout(fig: go.Figure, height: int = 320) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=24, b=8),
        paper_bgcolor="#FFFEFB",
        plot_bgcolor="#FFFEFB",
        font=dict(
            family="DM Sans, sans-serif",
            color="#182B2B",
            size=12,
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
        ),
        hovermode="x unified",
    )

    fig.update_xaxes(
        showgrid=False,
        linecolor="#E3E0D7",
        tickfont=dict(color="#687674"),
    )

    fig.update_yaxes(
        gridcolor="#EAE8E1",
        zeroline=False,
        tickfont=dict(color="#687674"),
    )

    return fig


def daily_dataframe(analytics: dict[str, Any]) -> pd.DataFrame:
    trends = analytics.get("daily_trends", [])

    if not trends:
        return pd.DataFrame()

    frame = pd.DataFrame(trends)

    if "date" in frame.columns:
        frame["date"] = pd.to_datetime(frame["date"])

    return frame


def display_daily_activity(
    analytics: dict[str, Any],
    *,
    show_escalations: bool = True,
) -> pd.DataFrame:
    frame = daily_dataframe(analytics)

    if frame.empty:
        empty_state("There is no daily activity data for this date range.")
        return frame

    available_series = [
        ("conversations", "Conversations"),
        ("resolved_conversations", "Resolved"),
    ]

    if show_escalations:
        available_series.append(("escalated_conversations", "Escalated"))

    fig = go.Figure()

    for field, label in available_series:
        if field in frame.columns:
            fig.add_trace(
                go.Scatter(
                    x=frame["date"],
                    y=frame[field],
                    mode="lines+markers",
                    name=label,
                    line=dict(width=2.5),
                    marker=dict(size=6),
                )
            )

    fig.update_layout(
        title="Daily support activity",
        xaxis_title=None,
        yaxis_title="Number of records",
    )

    st.plotly_chart(
        make_chart_layout(fig),
        use_container_width=True,
    )

    return frame


def display_breakdown(
    title: str,
    items: list[dict[str, Any]],
    *,
    empty_message: str = "No breakdown data is available for this report.",
) -> None:
    st.subheader(title)

    frame = breakdown_dataframe(items)

    if frame.empty:
        empty_state(empty_message)
        return

    st.dataframe(
        frame,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Count": st.column_config.NumberColumn(
                "Count",
                format="%d",
            ),
            "Share": st.column_config.NumberColumn(
                "Share",
                format="%.1f%%",
            ),
        },
    )


def get_weekly_report(
    client: DashboardAPIClient,
    week_start: date,
) -> dict[str, Any] | None:
    if week_start.weekday() != 0:
        st.error("The selected report week must start on a Monday.")
        return None

    try:
        with st.spinner("Retrieving weekly performance report..."):
            return client.get_weekly_report(week_start)

    except DashboardAPIError as exc:
        st.error(str(exc))
        return None


# ---------------------------------------------------------------------
# Sidebar: connection and navigation
# ---------------------------------------------------------------------

with st.sidebar:
    st.markdown(
        """
        <div class="brand-mark">NexaFlow<span style="color:#438D83">.</span></div>
        <div class="brand-sub">Support operations</div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("---")

    st.markdown("**Backend connection**")

    base_url = st.text_input(
        "FastAPI base URL",
        value=st.session_state.get(
            "dashboard_base_url",
            "http://127.0.0.1:8000",
        ),
        help="The address where your FastAPI application is running.",
    )

    api_key = st.text_input(
        "Support agent API key",
        type="password",
        value=st.session_state.get("dashboard_api_key", ""),
        help="Uses the existing SUPPORT_AGENT_API_KEY.",
    )

    connect_clicked = st.button(
        "Connect to support API",
        use_container_width=True,
        type="primary",
    )

    if connect_clicked:
        if not base_url.strip() or not api_key.strip():
            st.error("Enter both the API URL and API key.")
            st.session_state["dashboard_connected"] = False
        else:
            st.session_state["dashboard_base_url"] = base_url.strip()
            st.session_state["dashboard_api_key"] = api_key.strip()
            st.session_state["dashboard_connected"] = True
            st.rerun()

    if st.session_state.get("dashboard_connected"):
        st.markdown(
            '<div class="subtle">Connection details saved for this session.</div>',
            unsafe_allow_html=True,
        )

    st.markdown("---")
    st.markdown("**Workspace**")

    page = st.radio(
        "Navigation",
        [
            "Overview",
            "Conversations",
            "Escalations",
            "Satisfaction",
            "Reports",
        ],
        label_visibility="collapsed",
    )

    st.markdown("---")

    st.markdown(
        """
        <div class="subtle">
            NEXAFLOW SUPPORT SYSTEM<br>
            Administration workspace
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------
# Authentication gate
# ---------------------------------------------------------------------

if not st.session_state.get("dashboard_connected"):
    section_heading(
        "NEXAFLOW / ADMINISTRATION",
        "Support operations",
        "A clear view of customer support performance, operational pressure and satisfaction.",
    )

    st.markdown(
        """
        <div class="panel">
            <h3>Connect to your support system</h3>
            <p class="subtle">
                Enter your FastAPI address and support-agent API key
                in the sidebar to access the administration dashboard.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.stop()


client = DashboardAPIClient(
    base_url=st.session_state["dashboard_base_url"],
    api_key=st.session_state["dashboard_api_key"],
)


# ---------------------------------------------------------------------
# Date filters
# ---------------------------------------------------------------------

today = date.today()
default_start = today - timedelta(days=29)

with st.sidebar:
    st.markdown("**Reporting period**")

    selected_range = st.date_input(
        "Date range",
        value=(default_start, today),
        max_value=today,
        help="Conversation and ticket metrics use conversation creation dates. CSAT uses survey submission dates.",
    )

if not isinstance(selected_range, (tuple, list)) or len(selected_range) != 2:
    st.warning("Select both a start date and an end date.")
    st.stop()

start_date, end_date = selected_range

if start_date > end_date:
    st.error("The start date cannot be after the end date.")
    st.stop()

try:
    with st.spinner("Loading support analytics..."):
        analytics = client.get_analytics(start_date, end_date)

except DashboardAPIError as exc:
    st.error(str(exc))
    st.stop()

except Exception:
    st.error("An unexpected error occurred while loading analytics.")
    st.stop()


# ---------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------

if page == "Overview":

    section_heading(
        "OPERATIONS / OVERVIEW",
        "Support overview",
        f"Performance from {start_date:%d %b %Y} to {end_date:%d %b %Y}.",
    )

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    first_row = st.columns(4)

    with first_row[0]:
        metric_card(
            "CONVERSATIONS",
            format_number(analytics.get("conversation_volume")),
            "Created in selected period",
        )

    with first_row[1]:
        metric_card(
            "RESOLUTION RATE",
            format_percentage(analytics.get("resolution_rate")),
            f'{format_number(analytics.get("resolved_conversations"))} currently resolved or closed',
        )

    with first_row[2]:
        metric_card(
            "ESCALATION RATE",
            format_percentage(analytics.get("escalation_rate")),
            f'{format_number(analytics.get("escalated_conversations"))} escalated conversations',
        )

    with first_row[3]:
        metric_card(
            "AVERAGE CSAT",
            format_rating(analytics.get("average_csat")),
            f'{format_number(analytics.get("csat_responses"))} submitted responses',
        )

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    left, right = st.columns([1.7, 1])

    with left:
        st.subheader("Activity over time")
        display_daily_activity(analytics)

    with right:
        st.subheader("Operational snapshot")

        snapshot = pd.DataFrame(
            [
                {
                    "Measure": "Conversations",
                    "Value": analytics.get("conversation_volume", 0),
                },
                {
                    "Measure": "Linked Zendesk tickets",
                    "Value": analytics.get("ticket_volume", 0),
                },
                {
                    "Measure": "Escalated conversations",
                    "Value": analytics.get("escalated_conversations", 0),
                },
                {
                    "Measure": "Submitted CSAT responses",
                    "Value": analytics.get("csat_responses", 0),
                },
            ]
        )

        st.dataframe(
            snapshot,
            use_container_width=True,
            hide_index=True,
        )

        st.markdown(
            """
            <div class="panel">
                <div class="eyebrow">Interpretation</div>
                <p class="subtle">
                    Resolution rate reflects the current status of
                    conversations created during the selected period.
                    It is not a count of resolutions completed during
                    that period.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    st.subheader("Daily operational records")

    daily = daily_dataframe(analytics)

    if daily.empty:
        empty_state("No daily records are available for this period.")
    else:
        display_columns = [
            column
            for column in [
                "date",
                "conversations",
                "resolved_conversations",
                "escalated_conversations",
                "tickets_created",
                "csat_responses",
                "average_csat",
            ]
            if column in daily.columns
        ]

        display_daily = daily[display_columns].copy()

        if "date" in display_daily.columns:
            display_daily["date"] = display_daily["date"].dt.strftime("%d %b %Y")

        st.dataframe(
            display_daily,
            use_container_width=True,
            hide_index=True,
        )

        st.download_button(
            "Download daily analytics CSV",
            data=display_daily.to_csv(index=False).encode("utf-8"),
            file_name="nexaflow_daily_analytics.csv",
            mime="text/csv",
        )


# ---------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------

elif page == "Conversations":

    section_heading(
        "OPERATIONS / CUSTOMER CONTACT",
        "Conversation analysis",
        "Understand conversation volume and the customer issues appearing in support reports.",
    )

    col1, col2 = st.columns(2)

    with col1:
        metric_card(
            "TOTAL CONVERSATIONS",
            format_number(analytics.get("conversation_volume")),
            "Created in selected period",
        )

    with col2:
        metric_card(
            "LINKED TICKETS",
            format_number(analytics.get("ticket_volume")),
            "Distinct Zendesk ticket IDs",
        )

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    st.subheader("Conversation activity")
    display_daily_activity(
        analytics,
        show_escalations=False,
    )

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    st.subheader("Customer intent breakdown")

    st.caption(
        "Intent breakdowns come from the weekly reporting endpoint. "
        "Select a report week below to inspect its issue distribution."
    )

    selected_week = st.date_input(
        "Report week (choose a Monday)",
        value=previous_week_monday(),
        max_value=today,
        key="conversation_report_week",
    )

    if selected_week.weekday() != 0:
        st.warning("Please select a Monday.")
    else:
        report = get_weekly_report(client, selected_week)

        if report:
            display_breakdown(
                "Most common customer intents",
                report.get("top_customer_intents", []),
            )


# ---------------------------------------------------------------------
# Escalations
# ---------------------------------------------------------------------

elif page == "Escalations":

    section_heading(
        "OPERATIONS / SERVICE RISK",
        "Escalation analysis",
        "Monitor escalated conversations and identify recurring reasons for human intervention.",
    )

    col1, col2 = st.columns(2)

    with col1:
        metric_card(
            "ESCALATED CONVERSATIONS",
            format_number(analytics.get("escalated_conversations")),
            "Based on stored escalation flags",
        )

    with col2:
        metric_card(
            "ESCALATION RATE",
            format_percentage(analytics.get("escalation_rate")),
            "Share of selected conversations",
        )

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    st.subheader("Escalation activity over time")
    display_daily_activity(analytics)

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    selected_week = st.date_input(
        "Escalation report week (choose a Monday)",
        value=previous_week_monday(),
        max_value=today,
        key="escalation_report_week",
    )

    if selected_week.weekday() != 0:
        st.warning("Please select a Monday.")
    else:
        report = get_weekly_report(client, selected_week)

        if report:
            left, right = st.columns(2)

            with left:
                display_breakdown(
                    "Most escalated customer intents",
                    report.get("top_escalated_intents", []),
                )

            with right:
                display_breakdown(
                    "Top escalation reasons",
                    report.get("top_escalation_reasons", []),
                )

            insights = report.get("insights", [])

            st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)
            st.subheader("Operational insights")

            if insights:
                for insight in insights:
                    st.markdown(f"- {insight}")
            else:
                empty_state("No operational insights were generated.")


# ---------------------------------------------------------------------
# Customer satisfaction
# ---------------------------------------------------------------------

elif page == "Satisfaction":

    section_heading(
        "CUSTOMER EXPERIENCE / CSAT",
        "Customer satisfaction",
        "Review submitted customer ratings and changes in satisfaction over time.",
    )

    col1, col2 = st.columns(2)

    with col1:
        metric_card(
            "AVERAGE CSAT",
            format_rating(analytics.get("average_csat")),
            "Scale of 1 to 5",
        )

    with col2:
        metric_card(
            "RESPONSES",
            format_number(analytics.get("csat_responses")),
            "Submitted and valid ratings",
        )

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    daily = daily_dataframe(analytics)

    st.subheader("Satisfaction trend")

    if daily.empty or "average_csat" not in daily.columns:
        empty_state("There are no submitted satisfaction ratings in this period.")
    else:
        satisfaction = daily.dropna(subset=["average_csat"])

        if satisfaction.empty:
            empty_state("There are no valid daily satisfaction averages to display.")
        else:
            fig = px.line(
                satisfaction,
                x="date",
                y="average_csat",
                markers=True,
                labels={
                    "date": "Date",
                    "average_csat": "Average rating",
                },
            )

            fig.update_yaxes(
                range=[0, 5],
                dtick=1,
                title="Average rating (out of 5)",
            )

            st.plotly_chart(
                make_chart_layout(fig),
                use_container_width=True,
            )

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    st.subheader("Daily satisfaction responses")

    if daily.empty:
        empty_state("No daily satisfaction data is available.")
    else:
        csat_columns = [
            column
            for column in [
                "date",
                "csat_responses",
                "average_csat",
            ]
            if column in daily.columns
        ]

        csat_table = daily[csat_columns].copy()

        if "date" in csat_table.columns:
            csat_table["date"] = csat_table["date"].dt.strftime("%d %b %Y")

        st.dataframe(
            csat_table,
            use_container_width=True,
            hide_index=True,
        )

        st.download_button(
            "Download satisfaction CSV",
            data=csat_table.to_csv(index=False).encode("utf-8"),
            file_name="nexaflow_satisfaction.csv",
            mime="text/csv",
        )

    st.caption(
        "Only submitted responses with valid ratings from 1 to 5 "
        "are included. CSAT is filtered by survey submission date."
    )


# ---------------------------------------------------------------------
# Weekly reports
# ---------------------------------------------------------------------

elif page == "Reports":

    section_heading(
        "INTELLIGENCE / WEEKLY REPORTING",
        "Weekly performance reports",
        "Compare support performance across consecutive Monday–Sunday periods.",
    )

    selected_week = st.date_input(
        "Report week (choose a Monday)",
        value=previous_week_monday(),
        max_value=today,
        key="weekly_report_week",
    )

    if selected_week.weekday() != 0:
        st.warning(
            "Weekly reports must begin on a Monday. " "Please change the selected date."
        )
        st.stop()

    report = get_weekly_report(client, selected_week)

    if not report:
        st.stop()

    current = report.get("current_metrics", {})
    previous = report.get("previous_metrics", {})
    comparisons = report.get("metric_comparisons", {})

    st.markdown(
        f"""
        <div class="eyebrow">REPORTING PERIOD</div>
        <h2>
            {report.get("period_start", "—")}
            — {report.get("period_end", "—")}
        </h2>
        <p class="subtle">
            Compared with {report.get("previous_period_start", "—")}
            — {report.get("previous_period_end", "—")}
        </p>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    comparison_metrics = [
        ("conversation_volume", "Conversations", "number"),
        ("ticket_volume", "Tickets", "number"),
        ("resolution_rate", "Resolution rate", "percentage"),
        ("escalation_rate", "Escalation rate", "percentage"),
        ("average_csat", "Average CSAT", "rating"),
        ("csat_responses", "CSAT responses", "number"),
    ]

    for row_start in range(0, len(comparison_metrics), 3):
        columns = st.columns(3)

        for column, metric in zip(
            columns,
            comparison_metrics[row_start : row_start + 3],
        ):
            key, label, value_type = metric
            comparison = comparisons.get(key, {})

            current_value = comparison.get(
                "current",
                current.get(key),
            )

            previous_value = comparison.get(
                "previous",
                previous.get(key),
            )

            if value_type == "percentage":
                current_display = format_percentage(current_value)
                previous_display = format_percentage(previous_value)

            elif value_type == "rating":
                current_display = format_rating(current_value)
                previous_display = format_rating(previous_value)

            else:
                current_display = format_number(current_value)
                previous_display = format_number(previous_value)

            with column:
                metric_card(
                    label.upper(),
                    current_display,
                    f"Previous period: {previous_display}",
                )

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    st.subheader("Customer issues and escalation patterns")

    left, right = st.columns(2)

    with left:
        display_breakdown(
            "Top customer intents",
            report.get("top_customer_intents", []),
        )

    with right:
        display_breakdown(
            "Top escalated intents",
            report.get("top_escalated_intents", []),
        )

    display_breakdown(
        "Top escalation reasons",
        report.get("top_escalation_reasons", []),
    )

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    st.subheader("What the data tells us")

    insights = report.get("insights", [])

    if insights:
        for insight in insights:
            st.markdown(f"- {insight}")
    else:
        empty_state("No automated insights were generated for this week.")

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    st.subheader("Data interpretation notes")

    notes = report.get("data_notes", [])

    if notes:
        for note in notes:
            st.markdown(f"- {note}")
    else:
        st.caption("No additional data notes were supplied.")

    st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

    st.subheader("Full weekly report")

    markdown_report = report.get("markdown_report", "")

    if markdown_report:
        st.markdown(markdown_report)

        st.download_button(
            "Download weekly report (.md)",
            data=markdown_report.encode("utf-8"),
            file_name=(
                f"nexaflow_weekly_report_"
                f"{report.get('period_start', selected_week.isoformat())}.md"
            ),
            mime="text/markdown",
        )
    else:
        empty_state("The API did not return a Markdown report.")


# ---------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------

st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)

st.markdown(
    """
    <div class="subtle" style="text-align:center; padding: 10px 0;">
        NEXAFLOW SUPPORT OPERATIONS
        <span style="color:#438D83;"> · </span>
        Administration dashboard
    </div>
    """,
    unsafe_allow_html=True,
)
