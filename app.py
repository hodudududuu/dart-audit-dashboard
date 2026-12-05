"""
④ 대시보드
Streamlit으로 회사별 재무비율 추이, 이상 변동 계정, AI 감사 메모를 한 화면에 보여줍니다.

실행 방법:
    pip install streamlit
    streamlit run app.py
"""

import json

import pandas as pd
import streamlit as st

st.set_page_config(page_title="감사 대상 기업 재무분석 대시보드", page_icon="📊", layout="wide")

RISK_STYLE = {"높음": st.error, "보통": st.warning, "낮음": st.success}

# 글씨 크기 조절 (숫자를 바꾸면 전체 크기가 바뀌어요. 기본 Streamlit은 16px)
BASE_FONT_PX = 14
st.markdown(f"""
<style>
  html {{ font-size: {BASE_FONT_PX}px; }}
  .block-container {{ padding-top: 2rem; }}
  h1 {{ font-size: 2.1rem !important; }}
  h2, h3 {{ font-size: 1.35rem !important; }}
  h4 {{ font-size: 1.1rem !important; }}
  [data-testid="stMarkdownContainer"] p,
  [data-testid="stMarkdownContainer"] li {{ font-size: 0.95rem; }}
  [data-testid="stMetricValue"] {{ font-size: 1.7rem; }}
  [data-testid="stMetricLabel"] p {{ font-size: 0.9rem; }}
  [data-testid="stSidebar"] p {{ font-size: 0.9rem; }}
  .audit-line {{ display: flex; flex-wrap: wrap; gap: 6px 10px; margin: 4px 0 12px; }}
  .audit-chip {{ background: #F3F4F6; border-radius: 999px; padding: 4px 12px; font-size: 0.9rem; }}
  .audit-chip.hanul {{ background: #E0E7FF; color: #1E3A8A; font-weight: 700; }}

  /* ---------- 휴대폰 화면 (폭 640px 이하) ---------- */
  @media (max-width: 640px) {{
    html {{ font-size: 13px; }}
    .block-container {{ padding: 1rem 0.9rem 3rem; }}
    h1 {{ font-size: 1.6rem !important; }}
    h2, h3 {{ font-size: 1.15rem !important; }}
    [data-testid="stMetricValue"] {{ font-size: 1.3rem; }}
    /* 핵심 지표 카드를 한 줄에 2개씩 */
    .st-key-kpi [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; gap: 0.6rem; }}
    .st-key-kpi [data-testid="stColumn"], .st-key-kpi [data-testid="column"] {{
      min-width: calc(50% - 0.6rem) !important; flex: 1 1 calc(50% - 0.6rem) !important; }}
    .st-key-kpi [data-testid="stMetric"] {{ background: #F9FAFB; border-radius: 10px; padding: 8px 10px; }}
    /* 탭 이름이 화면을 넘지 않게 */
    button[data-baseweb="tab"] p {{ font-size: 0.85rem; }}
  }}
</style>
""", unsafe_allow_html=True)


@st.cache_data
def load():
    ratios = pd.read_csv("data/ratios.csv")
    anomalies = pd.read_csv("data/anomalies.csv")
    auditors = pd.read_csv("data/auditors.csv").fillna("")
    try:
        with open("data/ai_comments.json", encoding="utf-8") as f:
            comments = json.load(f)
    except FileNotFoundError:
        comments = {}
    return ratios, anomalies, auditors, comments


def short_auditor(name):
    """'한울회계법인' → '한울'처럼 짧게."""
    return str(name).replace("회계법인", "").replace("(주)", "").strip() or "정보 없음"


def fmt(value, unit=""):
    if value is None or pd.isna(value):
        return "-"
    return f"{value:,.1f}{unit}"


def delta(now, before, unit="%p"):
    if any(v is None or pd.isna(v) for v in (now, before)):
        return None
    return f"{now - before:+,.1f}{unit}"


ratios, anomalies, auditors, comments = load()
companies = list(ratios["company"].unique())

# ---------------------------------------------------------------
# 사이드바
# ---------------------------------------------------------------
with st.sidebar:
    st.title("📊 재무분석 대시보드")
    st.caption("한울회계법인 감사 대상 상장사 5곳의 최근 3개년 분석적 검토")
    st.markdown(
        "**이상 변동 기준**  \n"
        "전년 대비 20% 이상 변동 **그리고** 변동액이 자산총계의 1% 이상인 개별 계정\n\n"
        "**데이터 출처**  \n"
        "DART 사업보고서 (연결 기준, 없으면 별도)\n\n"
        "**AI 감사 메모**  \n"
        "Claude가 작성한 초안이며, 원인은 가설입니다. 실제 판단은 주석·증빙 확인이 필요합니다."
    )

# ---------------------------------------------------------------
# 머리말: 회사명, 감사인 이력, 위험 수준
# ---------------------------------------------------------------
# 휴대폰에서는 사이드바가 접혀 있어서, 회사 선택은 본문 맨 위에 둬요
company = st.selectbox("회사 선택", companies)
r = ratios[ratios["company"] == company].sort_values("year")
latest, prev = r.iloc[-1], (r.iloc[-2] if len(r) > 1 else None)
comment = comments.get(company, {})

st.title(company)

# 감사인 이력: 화면 폭에 맞춰 자동으로 줄바꿈되는 '칩' 모양
aud = auditors[auditors["company"] == company].sort_values("year")
chips = []
for _, a in aud.iterrows():
    hanul = "한울" in str(a["auditor"])
    chips.append(f'<span class="audit-chip{" hanul" if hanul else ""}">'
                 f'{int(a["year"])} {"✅ " if hanul else ""}{short_auditor(a["auditor"])} · {a["opinion"] or "-"}</span>')
st.markdown(f'<div class="audit-line">{"".join(chips)}</div>', unsafe_allow_html=True)

names = [short_auditor(x) for x in aud["auditor"]]
for i in range(1, len(names)):
    if names[i] != names[i - 1] and names[i - 1] != "정보 없음":
        st.info(f"🔄 {int(aud.iloc[i]['year'])}년 감사인 교체: {names[i - 1]} → {names[i]}"
                + (" (한울 초도감사)" if "한울" in names[i] else ""))

if comment:
    show = RISK_STYLE.get(comment.get("risk_level"), st.info)
    show(f"**AI 판단 위험 수준: {comment.get('risk_level', '-')}** — {comment.get('risk_reason', '')}")

# ---------------------------------------------------------------
# 핵심 지표
# ---------------------------------------------------------------
st.subheader(f"{int(latest['year'])}년 핵심 지표")
kpi = st.container(key="kpi")
m = kpi.columns(5)
m[0].metric("매출액", fmt(latest["매출액(억원)"], "억"),
            None if prev is None else delta(latest["매출액(억원)"], prev["매출액(억원)"], "억"))
m[1].metric("영업이익률", fmt(latest["영업이익률(%)"], "%"),
            None if prev is None else delta(latest["영업이익률(%)"], prev["영업이익률(%)"]))
m[2].metric("부채비율", fmt(latest["부채비율(%)"], "%"),
            None if prev is None else delta(latest["부채비율(%)"], prev["부채비율(%)"]), delta_color="inverse")
m[3].metric("유동비율", fmt(latest["유동비율(%)"], "%"),
            None if prev is None else delta(latest["유동비율(%)"], prev["유동비율(%)"]))
m[4].metric("매출채권회전일수", fmt(latest["매출채권회전일수"], "일"),
            None if prev is None else delta(latest["매출채권회전일수"], prev["매출채권회전일수"], "일"),
            delta_color="inverse")

# ---------------------------------------------------------------
# 탭
# ---------------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs(["📈 추이", "🔍 이상 변동 계정", "📝 AI 감사 메모", "🏢 5개사 비교"])

with tab1:
    # 차트 라이브러리가 괄호·% 같은 기호가 든 이름을 잘 못 읽을 때가 있어서 이름을 단순하게 바꿔요
    chart = r.copy()
    chart["year"] = chart["year"].astype(str)
    chart = chart.set_index("year").rename(columns={
        "매출액(억원)": "매출액", "영업이익률(%)": "영업이익률", "순이익률(%)": "순이익률",
        "부채비율(%)": "부채비율", "유동비율(%)": "유동비율"})
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**매출액 (억원)**")
        st.bar_chart(chart[["매출액"]])
        st.markdown("**안정성: 부채비율·유동비율 (%)**")
        st.line_chart(chart[["부채비율", "유동비율"]])
    with c2:
        st.markdown("**수익성: 영업이익률·순이익률 (%)**")
        st.line_chart(chart[["영업이익률", "순이익률"]])
        st.markdown("**활동성: 회전일수 (일)**")
        st.line_chart(chart[["매출채권회전일수", "재고자산회전일수"]])
    with st.expander("전체 지표 표 보기"):
        st.dataframe(r.drop(columns="company").set_index("year"))
        st.caption("※ 순손실인 해의 '영업현금흐름/순이익'은 부호가 뒤집혀 해석에 주의가 필요합니다.")

with tab2:
    a = anomalies[anomalies["company"] == company]
    if a.empty:
        st.write("기준에 해당하는 이상 변동 계정이 없어요.")
    else:
        years = sorted(a["year"].unique(), reverse=True)
        year = st.radio("연도", years, horizontal=True, format_func=lambda y: f"{y}년 (전년 대비)")
        view = a[a["year"] == year].drop(columns=["company", "year"])
        st.dataframe(view, hide_index=True)
        st.caption("자산총계 대비(%)가 클수록 재무제표에 미치는 영향이 큰 변동이에요.")

with tab3:
    if not comment:
        st.write("AI 메모가 없어요. `python ai_comment.py`를 먼저 실행하세요.")
    else:
        st.markdown(f"**개요**  \n{comment.get('overview', '')}")
        if comment.get("first_year_audit_note"):
            st.info(f"**초도감사 유의사항**  \n{comment['first_year_audit_note']}")
        st.markdown("#### 중점 감사 영역")
        for i, f in enumerate(comment.get("focus_areas", [])):
            with st.expander(f"{i + 1}. {f.get('account', '')}", expanded=(i == 0)):
                st.markdown(f"**확인된 변동**  \n{f.get('observation', '')}")
                st.markdown("**가능한 원인 (가설)**")
                for h in f.get("hypotheses", []):
                    st.markdown(f"- {h}")
                st.markdown("**감사 절차**")
                for p in f.get("procedures", []):
                    st.checkbox(p, key=f"{company}-{i}-{p}")
        st.markdown("#### 경영진 질문")
        for q in comment.get("questions_for_management", []):
            st.markdown(f"- {q}")
        st.caption("※ AI가 작성한 초안입니다. 수치는 DART 데이터와 대조했으며, 원인은 주석·증빙으로 확인해야 합니다.")

with tab4:
    latest_year = int(ratios["year"].max())
    metric_cols = [c for c in ratios.columns if c not in ("company", "year")]
    metric = st.selectbox("비교할 지표", metric_cols, index=metric_cols.index("영업이익률(%)"))
    comp = ratios[ratios["year"] == latest_year].set_index("company")
    st.markdown(f"**{latest_year}년 {metric}**")
    st.bar_chart(comp[[metric]].rename(columns={metric: "값"}))
    st.dataframe(comp.drop(columns="year"))

st.divider()
st.caption("Python · OpenDART API · Claude API · Streamlit으로 만든 개인 학습 프로젝트입니다. "
           "투자 판단이나 실제 감사 의견이 아닙니다.")
