"""
EcoPrompt+ — AI-Powered Sustainable Coding Assistant
Main Streamlit application (complete MVP rewrite).

Run with:  streamlit run app.py
"""

from __future__ import annotations

import os
import textwrap
from pathlib import Path
from typing import Any

import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

# ── Service / util imports ────────────────────────────────────────────────────
from services.ai_service import AIService
from services.carbon_service import measure_carbon, estimate_carbon_savings
from services.code_analysis import analyze_code, AnalysisResult
from services.execution_service import execute_code
from services.optimization_service import run_optimization
from utils.helpers import (
    SAMPLE_CODES,
    format_bytes,
    format_time,
    get_status_badge,
    score_to_grade,
)
from utils.report_generator import generate_report

# ── Environment ───────────────────────────────────────────────────────────────
load_dotenv()

# ─────────────────────────────────────────────────────────────────────────────
# PAGE CONFIG  (must be the very first Streamlit call)
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="EcoPrompt+",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─────────────────────────────────────────────────────────────────────────────
# CUSTOM CSS — premium dark theme
# ─────────────────────────────────────────────────────────────────────────────
st.markdown(
    """
    <style>
    /* ── Google Fonts ───────────────────────────────────────────────── */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

    /* ── Root variables ─────────────────────────────────────────────── */
    :root {
        --bg:          #0a0a0a;
        --surface:     #111111;
        --surface2:    #1a1a1a;
        --border:      #2a2a2a;
        --accent:      #10b981;
        --accent-dim:  #065f46;
        --text:        #e5e7eb;
        --text-muted:  #6b7280;
        --red:         #ef4444;
        --amber:       #f59e0b;
        --radius:      12px;
    }

    /* ── Global resets ──────────────────────────────────────────────── */
    html, body, [data-testid="stAppViewContainer"],
    [data-testid="stHeader"], .main { background-color: var(--bg) !important; }

    * { font-family: 'Inter', sans-serif; }

    /* ── Sidebar ────────────────────────────────────────────────────── */
    [data-testid="stSidebar"] {
        background-color: var(--surface) !important;
        border-right: 1px solid var(--border);
    }

    /* ── Typography ─────────────────────────────────────────────────── */
    h1, h2, h3, h4 { color: var(--text) !important; font-weight: 700; }
    p, li, label, span { color: var(--text) !important; }
    code, pre { font-family: 'JetBrains Mono', monospace !important; }

    /* ── Metric card ────────────────────────────────────────────────── */
    .metric-card {
        background: var(--surface2);
        border: 1px solid var(--border);
        border-radius: var(--radius);
        padding: 18px 22px;
        text-align: center;
        transition: border-color .2s;
    }
    .metric-card:hover { border-color: var(--accent); }
    .metric-value { font-size: 2rem; font-weight: 700; color: var(--accent); }
    .metric-label { font-size: .8rem; color: var(--text-muted); text-transform: uppercase; letter-spacing: .06em; margin-top: 4px; }

    /* ── Badge ──────────────────────────────────────────────────────── */
    .badge-green  { color: #10b981; font-weight: 600; }
    .badge-orange { color: #f59e0b; font-weight: 600; }
    .badge-red    { color: #ef4444; font-weight: 600; }

    /* ── Score bar ──────────────────────────────────────────────────── */
    .score-bar-wrap { margin: 6px 0; }
    .score-bar-label { display: flex; justify-content: space-between; font-size: .85rem; color: var(--text-muted); }
    .score-bar-bg { background: var(--border); border-radius: 99px; height: 8px; }
    .score-bar-fill { height: 8px; border-radius: 99px; background: linear-gradient(90deg, #065f46, #10b981); }

    /* ── Findings list ──────────────────────────────────────────────── */
    .finding-error   { border-left: 3px solid var(--red);   padding-left: 10px; margin: 6px 0; }
    .finding-warning { border-left: 3px solid var(--amber);  padding-left: 10px; margin: 6px 0; }
    .finding-info    { border-left: 3px solid var(--accent); padding-left: 10px; margin: 6px 0; }

    /* ── Code diff ──────────────────────────────────────────────────── */
    .diff-wrap { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }

    /* ── Buttons ────────────────────────────────────────────────────── */
    .stButton > button {
        background: var(--accent) !important;
        color: #000 !important;
        border: none !important;
        border-radius: 8px !important;
        font-weight: 600 !important;
        transition: opacity .15s !important;
    }
    .stButton > button:hover { opacity: .85 !important; }

    /* ── Tabs ───────────────────────────────────────────────────────── */
    [data-baseweb="tab-list"] { border-bottom: 1px solid var(--border) !important; }
    [data-baseweb="tab"] { color: var(--text-muted) !important; }
    [aria-selected="true"] { color: var(--accent) !important; border-bottom: 2px solid var(--accent) !important; }

    /* ── Text / select inputs ───────────────────────────────────────── */
    .stTextArea textarea, .stTextInput input, .stSelectbox select {
        background: var(--surface2) !important;
        border: 1px solid var(--border) !important;
        color: var(--text) !important;
        border-radius: 8px !important;
        font-family: 'JetBrains Mono', monospace !important;
    }

    /* ── Hero ───────────────────────────────────────────────────────── */
    .hero {
        background: linear-gradient(135deg, #0a0a0a 0%, #0d1f15 100%);
        border: 1px solid var(--accent-dim);
        border-radius: var(--radius);
        padding: 32px 40px;
        margin-bottom: 24px;
    }
    .hero h1 { font-size: 2.4rem !important; margin: 0 0 6px; }
    .hero p  { color: var(--text-muted) !important; font-size: 1rem; margin: 0; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ─────────────────────────────────────────────────────────────────────────────
# SESSION STATE
# ─────────────────────────────────────────────────────────────────────────────
_DEFAULTS: dict[str, Any] = {
    "code": "",
    "exec_result": None,
    "analysis_result": None,
    "ai_review": None,
    "carbon_metrics": None,
    "opt_result": None,
    "groq_key": os.getenv("GROQ_API_KEY", ""),
    "ai_service": None,
}
for _k, _v in _DEFAULTS.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v


# ─────────────────────────────────────────────────────────────────────────────
# HELPER: build / validate AIService
# ─────────────────────────────────────────────────────────────────────────────
def _get_ai_service() -> AIService | None:
    key = st.session_state.groq_key.strip()
    if not key:
        return None
    svc = st.session_state.ai_service
    if svc is None:
        svc = AIService(api_key=key)
        st.session_state.ai_service = svc
    return svc


# ─────────────────────────────────────────────────────────────────────────────
# HELPER: Plotly dark theme factory
# ─────────────────────────────────────────────────────────────────────────────
_PLOTLY_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(color="#e5e7eb", family="Inter"),
    margin=dict(t=40, b=20, l=20, r=20),
)


# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────────────────────────────────────
with st.sidebar:
    # Logo
    logo_path = Path("assets/logo.png")
    if logo_path.exists():
        st.image(str(logo_path), width=48)

    st.markdown("## 🌱 EcoPrompt+")
    st.caption("AI-Powered Sustainable Coding Assistant")
    st.divider()

    # ── API Key ──────────────────────────────────────────────────────────
    st.markdown("### 🔑 Groq API Key")
    groq_input = st.text_input(
        "Paste your Groq API key",
        value=st.session_state.groq_key,
        type="password",
        placeholder="gsk_...",
        label_visibility="collapsed",
    )
    if groq_input != st.session_state.groq_key:
        st.session_state.groq_key = groq_input
        st.session_state.ai_service = None  # invalidate cached service

    if st.session_state.groq_key:
        svc = _get_ai_service()
        if svc:
            connected = svc.check_connection()
            if connected:
                st.success("🟢 API connected")
            else:
                st.error("🔴 API key invalid or unreachable")
    else:
        st.info("No key — AI features use rule-based fallback")

    st.divider()

    # ── Code input ───────────────────────────────────────────────────────
    st.markdown("### 📂 Code Input")

    # File uploader
    uploaded = st.file_uploader(
        "Upload a .py file",
        type=["py"],
        label_visibility="collapsed",
    )
    if uploaded is not None:
        st.session_state.code = uploaded.read().decode("utf-8")

    # Sample playground
    st.markdown("**Or choose a sample:**")
    sample_choice = st.selectbox(
        "Samples",
        options=["— none —"] + list(SAMPLE_CODES.keys()),
        label_visibility="collapsed",
    )
    if sample_choice != "— none —":
        st.session_state.code = SAMPLE_CODES[sample_choice]

    st.divider()

    # ── Action buttons ───────────────────────────────────────────────────
    run_analysis = st.button("🚀 Analyse Code", use_container_width=True)
    run_optimize = st.button("✨ Optimise My Code", use_container_width=True)
    if st.button("🔄 Re-analyse", use_container_width=True):
        # Clear cached results, keep code
        for _k in ("exec_result", "analysis_result", "ai_review",
                   "carbon_metrics", "opt_result"):
            st.session_state[_k] = None
        run_analysis = True

    st.divider()
    st.caption("EcoPrompt+ v2.0 · Groq · CodeCarbon · Plotly")


# ─────────────────────────────────────────────────────────────────────────────
# HERO
# ─────────────────────────────────────────────────────────────────────────────
st.markdown(
    """
    <div class="hero">
        <h1>🌱 EcoPrompt+</h1>
        <p>Analyse · Optimise · Reduce Carbon — AI-powered sustainable coding assistant</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ─────────────────────────────────────────────────────────────────────────────
# CODE EDITOR (centre stage)
# ─────────────────────────────────────────────────────────────────────────────
st.session_state.code = st.text_area(
    "Paste your Python code:",
    value=st.session_state.code,
    height=240,
    placeholder="# Paste or upload Python code, or pick a sample from the sidebar…",
    label_visibility="collapsed",
)


# ─────────────────────────────────────────────────────────────────────────────
# ANALYSIS PIPELINE
# ─────────────────────────────────────────────────────────────────────────────
def _run_analysis_pipeline(code: str) -> None:
    """Execute all analysis steps and store results in session state."""
    if not code.strip():
        st.warning("⚠️ Please paste or upload some Python code first.")
        return

    with st.spinner("Running security scan & executing code…"):
        st.session_state.exec_result = execute_code(code)

    with st.spinner("Running static analysis (AST + Pylint + Radon)…"):
        st.session_state.analysis_result = analyze_code(code)

    ai = _get_ai_service()
    if ai:
        with st.spinner("Requesting AI code review from Groq…"):
            st.session_state.ai_review = ai.review_code(code)

    with st.spinner("Measuring carbon footprint…"):
        try:
            st.session_state.carbon_metrics = measure_carbon(code)
        except Exception:
            st.session_state.carbon_metrics = None


def _run_optimization_pipeline(code: str) -> None:
    """Run AI optimization and store result in session state."""
    if not code.strip():
        st.warning("⚠️ Please paste or upload some Python code first.")
        return

    ai = _get_ai_service()
    if ai is None:
        st.error("A Groq API key is required to optimise code.")
        return

    analysis_ctx = ""
    if st.session_state.analysis_result:
        ar: AnalysisResult = st.session_state.analysis_result
        analysis_ctx = "\n".join(
            f"[{f.severity.upper()}] line {f.line}: {f.message}"
            for f in ar.findings[:20]
        )

    with st.spinner("Asking Groq to optimise your code…"):
        st.session_state.opt_result = run_optimization(
            code, ai, analysis_context=analysis_ctx
        )


if run_analysis:
    _run_analysis_pipeline(st.session_state.code)

if run_optimize:
    _run_optimization_pipeline(st.session_state.code)


# ─────────────────────────────────────────────────────────────────────────────
# RESULTS — only render when we have something to show
# ─────────────────────────────────────────────────────────────────────────────
has_results = any(
    st.session_state[k] is not None
    for k in ("exec_result", "analysis_result", "ai_review",
               "carbon_metrics", "opt_result")
)

if not has_results:
    st.info("Hit **🚀 Analyse Code** in the sidebar to get started.")
    st.stop()

# Pull session state into local names for readability
exec_res = st.session_state.exec_result
ar: AnalysisResult | None = st.session_state.analysis_result
ai_rev: dict | None = st.session_state.ai_review
carbon = st.session_state.carbon_metrics
opt = st.session_state.opt_result

(
    tab_overview,
    tab_static,
    tab_ai,
    tab_runtime,
    tab_carbon,
    tab_suggest,
    tab_opt,
    tab_report,
) = st.tabs([
    "📊 Overview",
    "🔍 Static Analysis",
    "🤖 AI Review",
    "⚡ Runtime",
    "🌱 Carbon Impact",
    "💡 Suggestions",
    "✨ Optimised Code",
    "📄 Report",
])


# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 — Overview
# ─────────────────────────────────────────────────────────────────────────────
with tab_overview:
    st.markdown("### Key Metrics")
    cols = st.columns(4)

    # Runtime
    with cols[0]:
        if exec_res:
            rt = getattr(exec_res, "runtime", 0.0) or 0.0
            badge_txt, badge_col = get_status_badge(rt, (0.5, 2.0))
            st.markdown(
                f"""<div class="metric-card">
                    <div class="metric-value">{format_time(rt)}</div>
                    <div class="metric-label">Runtime</div>
                    <div class="badge-{badge_col}">{badge_txt}</div>
                </div>""",
                unsafe_allow_html=True,
            )
        else:
            st.markdown('<div class="metric-card"><div class="metric-label">Runtime — N/A</div></div>', unsafe_allow_html=True)

    # Memory
    with cols[1]:
        if exec_res:
            mem = getattr(exec_res, "memory_used", 0.0) or 0.0
            badge_txt, badge_col = get_status_badge(mem, (50.0, 200.0))
            st.markdown(
                f"""<div class="metric-card">
                    <div class="metric-value">{format_bytes(mem * 1024 * 1024)}</div>
                    <div class="metric-label">Memory</div>
                    <div class="badge-{badge_col}">{badge_txt}</div>
                </div>""",
                unsafe_allow_html=True,
            )
        else:
            st.markdown('<div class="metric-card"><div class="metric-label">Memory — N/A</div></div>', unsafe_allow_html=True)

    # Quality Score
    with cols[2]:
        score = (ai_rev or {}).get("quality_score")
        if score is not None:
            grade = score_to_grade(score)
            badge_txt, badge_col = get_status_badge(score, (60.0, 80.0), reverse=True)
            st.markdown(
                f"""<div class="metric-card">
                    <div class="metric-value">{grade}</div>
                    <div class="metric-label">Quality ({score}/100)</div>
                    <div class="badge-{badge_col}">{badge_txt}</div>
                </div>""",
                unsafe_allow_html=True,
            )
        else:
            st.markdown('<div class="metric-card"><div class="metric-label">Quality — add Groq key</div></div>', unsafe_allow_html=True)

    # Carbon
    with cols[3]:
        if carbon:
            eg = carbon.emissions_grams
            badge_txt, badge_col = get_status_badge(eg, (0.01, 0.1))
            st.markdown(
                f"""<div class="metric-card">
                    <div class="metric-value">{eg:.4f}</div>
                    <div class="metric-label">gCO₂ emitted</div>
                    <div class="badge-{badge_col}">{badge_txt}</div>
                </div>""",
                unsafe_allow_html=True,
            )
        else:
            st.markdown('<div class="metric-card"><div class="metric-label">Carbon — N/A</div></div>', unsafe_allow_html=True)

    # Execution output
    if exec_res:
        st.markdown("---")
        st.markdown("### Execution Output")
        exec_status = getattr(exec_res, "status", "unknown")
        exec_ok = getattr(exec_res, "success", False)
        if exec_ok:
            st.success(f"✅ Completed in {format_time(getattr(exec_res, 'runtime', 0.0))}")
        else:
            err_type = getattr(exec_res, "error_type", "Error")
            err_msg  = getattr(exec_res, "error_message", "Unknown error")
            st.error(f"❌ {exec_status.upper()} — {err_type}: {err_msg}")

        stdout = getattr(exec_res, "stdout", "")
        stderr = getattr(exec_res, "stderr", "")
        if stdout:
            st.markdown("**stdout:**")
            st.code(stdout, language="text")
        if stderr and not exec_ok:
            st.markdown("**stderr:**")
            st.code(stderr, language="text")

        # AI error explanation
        if not exec_ok:
            ai = _get_ai_service()
            if ai and stderr:
                with st.expander("🤖 AI Error Explanation"):
                    with st.spinner("Asking Groq to explain the error…"):
                        expl = ai.explain_error(stderr, st.session_state.code)
                    st.markdown(f"**{expl.get('explanation', '')}**")
                    st.markdown(f"*Root cause:* {expl.get('root_cause', '')}")
                    st.markdown(f"*Fix:* {expl.get('fix', '')}")
                    if expl.get("corrected_code"):
                        st.code(expl["corrected_code"], language="python")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 2 — Static Analysis
# ─────────────────────────────────────────────────────────────────────────────
with tab_static:
    if ar is None:
        st.info("Run analysis first.")
    else:
        # Summary row
        errors   = [f for f in ar.findings if f.severity == "error"]
        warnings = [f for f in ar.findings if f.severity == "warning"]
        infos    = [f for f in ar.findings if f.severity == "info"]

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Pylint Score", f"{ar.pylint_score:.1f}/10")
        c2.metric("Maintainability", f"{ar.maintainability_index:.0f}/100")
        c3.metric("Errors", len(errors))
        c4.metric("Warnings", len(warnings))

        # LOC metrics
        if ar.loc_metrics:
            st.markdown("**Lines of Code**")
            lc1, lc2, lc3, lc4 = st.columns(4)
            lc1.metric("Total LOC", ar.loc_metrics.get("loc", 0))
            lc2.metric("Source LOC", ar.loc_metrics.get("sloc", 0))
            lc3.metric("Comments", ar.loc_metrics.get("comments", 0))
            lc4.metric("Blank", ar.loc_metrics.get("blank", 0))

        # Complexity scores
        if ar.complexity_scores:
            st.markdown("**Cyclomatic Complexity per Function**")
            rows_data = [
                {"Function": fn, "Complexity": v["complexity"], "Rank": v["rank"]}
                for fn, v in ar.complexity_scores.items()
            ]
            st.dataframe(rows_data, use_container_width=True)

        # Findings
        st.markdown("---")
        st.markdown(f"**Findings ({len(ar.findings)} total)**")
        _sev_class = {"error": "finding-error", "warning": "finding-warning", "info": "finding-info"}
        _sev_icon  = {"error": "🔴", "warning": "🟡", "info": "🔵"}

        for finding in ar.findings:
            css = _sev_class.get(finding.severity, "finding-info")
            icon = _sev_icon.get(finding.severity, "ℹ️")
            line_str = f"line {finding.line}" if finding.line else ""
            st.markdown(
                f"""<div class="{css}">
                    {icon} <strong>[{finding.category}]</strong> {line_str}<br>
                    <span style="color:#9ca3af">{finding.message}</span>
                </div>""",
                unsafe_allow_html=True,
            )

        if not ar.findings:
            st.success("🎉 No issues found!")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 3 — AI Review
# ─────────────────────────────────────────────────────────────────────────────
with tab_ai:
    if ai_rev is None:
        st.info("Add a Groq API key in the sidebar and re-run analysis to get AI code review.")
    else:
        st.markdown("### Code Quality Scores")

        score_items = [
            ("Quality",         ai_rev.get("quality_score", 0)),
            ("Maintainability", ai_rev.get("maintainability_score", 0)),
            ("Security",        ai_rev.get("security_score", 0)),
            ("Sustainability",  ai_rev.get("sustainability_score", 0)),
        ]

        # Radar chart via Plotly
        labels  = [s[0] for s in score_items]
        values  = [s[1] for s in score_items]
        fig_radar = go.Figure(go.Scatterpolar(
            r=values + [values[0]],
            theta=labels + [labels[0]],
            fill="toself",
            fillcolor="rgba(16,185,129,0.2)",
            line=dict(color="#10b981", width=2),
        ))
        fig_radar.update_layout(
            polar=dict(
                bgcolor="rgba(0,0,0,0)",
                radialaxis=dict(range=[0, 100], color="#6b7280"),
                angularaxis=dict(color="#6b7280"),
            ),
            **_PLOTLY_LAYOUT,
        )
        st.plotly_chart(fig_radar, use_container_width=True)

        # Score bars
        for label, score in score_items:
            pct = max(0, min(100, score))
            st.markdown(
                f"""<div class="score-bar-wrap">
                    <div class="score-bar-label"><span>{label}</span><span>{score}/100</span></div>
                    <div class="score-bar-bg">
                        <div class="score-bar-fill" style="width:{pct}%"></div>
                    </div>
                </div>""",
                unsafe_allow_html=True,
            )

        # Summary
        summary = ai_rev.get("summary", "")
        if summary:
            st.markdown("---")
            st.markdown("### Summary")
            st.write(summary)

        # Issues
        issues = ai_rev.get("issues", [])
        if issues:
            st.markdown("---")
            st.markdown("### Issues")
            for issue in issues:
                st.markdown(f"• {issue}")

        # Recommendations
        recs = ai_rev.get("recommendations", [])
        if recs:
            st.markdown("---")
            st.markdown("### Recommendations")
            for rec in recs:
                st.markdown(f"✅ {rec}")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 4 — Runtime
# ─────────────────────────────────────────────────────────────────────────────
with tab_runtime:
    if exec_res is None:
        st.info("Run analysis first.")
    else:
        runtime_s = getattr(exec_res, "runtime", 0.0) or 0.0
        memory_mb = getattr(exec_res, "memory_used", 0.0) or 0.0

        c1, c2 = st.columns(2)

        # Runtime gauge
        with c1:
            fig_rt = go.Figure(go.Indicator(
                mode="gauge+number",
                value=runtime_s,
                number={"suffix": " s", "font": {"color": "#10b981"}},
                gauge={
                    "axis": {"range": [0, 5], "tickcolor": "#6b7280"},
                    "bar": {"color": "#10b981"},
                    "bgcolor": "#1a1a1a",
                    "steps": [
                        {"range": [0, 0.5],  "color": "#0d1f15"},
                        {"range": [0.5, 2.0], "color": "#1f2d1c"},
                        {"range": [2.0, 5.0], "color": "#2d1515"},
                    ],
                    "threshold": {"line": {"color": "#ef4444", "width": 2}, "value": 2.0},
                },
                title={"text": "Runtime (s)", "font": {"color": "#e5e7eb"}},
            ))
            fig_rt.update_layout(**_PLOTLY_LAYOUT)
            st.plotly_chart(fig_rt, use_container_width=True)

        # Memory gauge
        with c2:
            fig_mem = go.Figure(go.Indicator(
                mode="gauge+number",
                value=memory_mb,
                number={"suffix": " MB", "font": {"color": "#10b981"}},
                gauge={
                    "axis": {"range": [0, 500], "tickcolor": "#6b7280"},
                    "bar": {"color": "#10b981"},
                    "bgcolor": "#1a1a1a",
                    "steps": [
                        {"range": [0, 50],   "color": "#0d1f15"},
                        {"range": [50, 200], "color": "#1f2d1c"},
                        {"range": [200, 500],"color": "#2d1515"},
                    ],
                    "threshold": {"line": {"color": "#ef4444", "width": 2}, "value": 200},
                },
                title={"text": "Memory (MB)", "font": {"color": "#e5e7eb"}},
            ))
            fig_mem.update_layout(**_PLOTLY_LAYOUT)
            st.plotly_chart(fig_mem, use_container_width=True)

        # stdout / stderr
        stdout = getattr(exec_res, "stdout", "")
        stderr = getattr(exec_res, "stderr", "")
        if stdout:
            st.markdown("**Program Output**")
            st.code(stdout, language="text")
        if stderr:
            st.markdown("**stderr**")
            st.code(stderr, language="text")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 5 — Carbon Impact
# ─────────────────────────────────────────────────────────────────────────────
with tab_carbon:
    if carbon is None:
        st.info("Carbon measurement failed or was not run.")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("CO₂ Emissions", f"{carbon.emissions_grams:.6f} g")
        c2.metric("Energy Consumed", f"{carbon.energy_kwh * 1e6:.4f} µWh")
        c3.metric("Duration", format_time(carbon.duration_seconds))

        # Emissions gauge
        fig_co2 = go.Figure(go.Indicator(
            mode="gauge+number+delta",
            value=carbon.emissions_grams,
            number={"suffix": " gCO₂", "font": {"size": 18, "color": "#10b981"}},
            gauge={
                "axis": {"range": [0, 1.0], "tickcolor": "#6b7280"},
                "bar": {"color": "#10b981"},
                "bgcolor": "#1a1a1a",
                "steps": [
                    {"range": [0, 0.01],  "color": "#0d1f15"},
                    {"range": [0.01, 0.1], "color": "#1f2d1c"},
                    {"range": [0.1, 1.0],  "color": "#2d1515"},
                ],
                "threshold": {"line": {"color": "#ef4444", "width": 2}, "value": 0.1},
            },
            title={"text": "Carbon Emissions (gCO₂)", "font": {"color": "#e5e7eb"}},
        ))
        fig_co2.update_layout(**_PLOTLY_LAYOUT)
        st.plotly_chart(fig_co2, use_container_width=True)

        # Metadata
        st.markdown("---")
        st.markdown(
            f"**Grid carbon intensity:** {carbon.carbon_intensity} kg CO₂/kWh (India avg)  \n"
            f"**CPU assumed TDP:** {carbon.cpu_power_watts} W"
        )


# ─────────────────────────────────────────────────────────────────────────────
# TAB 6 — Suggestions
# ─────────────────────────────────────────────────────────────────────────────
with tab_suggest:
    any_suggestions = False

    # AI recommendations
    recs = (ai_rev or {}).get("recommendations", [])
    if recs:
        any_suggestions = True
        st.markdown("### 🤖 AI Recommendations")
        for rec in recs:
            st.markdown(f"✅ {rec}")

    # Static analysis findings as actionable items
    if ar and ar.findings:
        any_suggestions = True
        st.markdown("### 🔍 Static Analysis Suggestions")
        for f in ar.findings:
            if f.severity in ("error", "warning"):
                icon = "🔴" if f.severity == "error" else "🟡"
                ln = f" (line {f.line})" if f.line else ""
                st.markdown(f"{icon} **{f.category}**{ln} — {f.message}")

    if not any_suggestions:
        st.success("🎉 No suggestions — your code looks great!")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 7 — Optimised Code
# ─────────────────────────────────────────────────────────────────────────────
with tab_opt:
    if opt is None:
        st.info("Click **✨ Optimise My Code** in the sidebar to generate an optimised version.")
    else:
        # Savings cards
        savings = opt.savings
        if savings:
            st.markdown("### 📈 Savings")
            sc1, sc2, sc3 = st.columns(3)
            rt_save  = savings.get("runtime_savings_pct", 0.0)
            mem_save = savings.get("memory_savings_pct", 0.0)
            co2_save = savings.get("carbon_savings_pct", 0.0)
            sc1.metric("Runtime",  f"{rt_save:+.1f}%",  delta_color="inverse")
            sc2.metric("Memory",   f"{mem_save:+.1f}%",  delta_color="inverse")
            sc3.metric("CO₂",      f"{co2_save:+.1f}%",  delta_color="inverse")

        # Before / after diff
        st.markdown("### Side-by-Side Comparison")
        d1, d2 = st.columns(2)
        with d1:
            st.markdown("**Original Code**")
            st.code(opt.original_code, language="python")
        with d2:
            st.markdown("**Optimised Code**")
            st.code(opt.optimized_code, language="python")

        # Explanation
        if opt.explanation:
            st.markdown("---")
            st.markdown("### What Changed")
            st.write(opt.explanation)

        if opt.improvements:
            st.markdown("### Improvements Applied")
            for imp in opt.improvements:
                st.markdown(f"✅ {imp}")

        # Before/after bar chart
        orig_m = opt.original_metrics
        opt_m  = opt.optimized_metrics
        if orig_m and opt_m:
            st.markdown("---")
            st.markdown("### Before vs After")
            metrics_to_show = {
                "Runtime (s)": ("runtime_seconds", orig_m, opt_m),
                "Memory (MB)": ("memory_mb", orig_m, opt_m),
            }
            bar_labels   = list(metrics_to_show.keys())
            orig_vals    = [orig_m.get(v[0], 0.0) for v in metrics_to_show.values()]
            opt_vals     = [opt_m.get(v[0], 0.0) for v in metrics_to_show.values()]
            fig_cmp = go.Figure(data=[
                go.Bar(name="Original",  x=bar_labels, y=orig_vals, marker_color="#6b7280"),
                go.Bar(name="Optimised", x=bar_labels, y=opt_vals,  marker_color="#10b981"),
            ])
            fig_cmp.update_layout(barmode="group", **_PLOTLY_LAYOUT)
            st.plotly_chart(fig_cmp, use_container_width=True)


# ─────────────────────────────────────────────────────────────────────────────
# TAB 8 — Report
# ─────────────────────────────────────────────────────────────────────────────
with tab_report:
    st.markdown("### 📄 Download PDF Report")
    st.write(
        "The report includes: executive summary, code analysis findings, "
        "runtime metrics, carbon impact, AI review, and optimisation results."
    )

    if st.button("📋 Generate PDF Report"):
        # Convert dataclass instances to plain dicts for the report generator
        def _exec_to_dict(er: Any) -> dict:
            if er is None:
                return {}
            return {
                "status": getattr(er, "status", "unknown"),
                "runtime": getattr(er, "runtime", 0.0),
                "memory_usage": getattr(er, "memory_used", 0.0),
                "error": getattr(er, "error_message", None),
            }

        def _analysis_to_dict(a: AnalysisResult | None) -> dict:
            if a is None:
                return {}
            return {
                "findings": [
                    {
                        "severity": f.severity,
                        "category": f.category,
                        "message": f.message,
                        "line": f.line,
                    }
                    for f in a.findings
                ],
                "pylint_score": a.pylint_score,
                "maintainability_index": a.maintainability_index,
                "loc_metrics": a.loc_metrics,
            }

        def _carbon_to_dict(c: Any) -> dict:
            if c is None:
                return {}
            return {
                "emissions": c.emissions_grams,
                "energy": c.energy_kwh,
                "duration": c.duration_seconds,
                "sustainability_rating": score_to_grade(
                    max(0, 100 - c.emissions_grams * 1000)
                ),
            }

        def _opt_to_dict(o: Any) -> dict:
            if o is None:
                return {}
            return {
                "improvements": getattr(o, "improvements", []),
                "before": {
                    "runtime_seconds": o.original_metrics.get("runtime_seconds", 0.0),
                    "memory_mb": o.original_metrics.get("memory_mb", 0.0),
                },
                "after": {
                    "runtime_seconds": o.optimized_metrics.get("runtime_seconds", 0.0),
                    "memory_mb": o.optimized_metrics.get("memory_mb", 0.0),
                },
            }

        report_data = {
            "code":               st.session_state.code,
            "execution_result":   _exec_to_dict(exec_res),
            "analysis_result":    _analysis_to_dict(ar),
            "ai_review":          ai_rev or {},
            "carbon_metrics":     _carbon_to_dict(carbon),
            "optimization_result": _opt_to_dict(opt),
        }

        with st.spinner("Building PDF…"):
            pdf_buf = generate_report(report_data)

        st.download_button(
            "💾 Download Report",
            data=pdf_buf,
            file_name="ecoprompt_report.pdf",
            mime="application/pdf",
        )
        st.success("PDF ready — click the button above to download.")
