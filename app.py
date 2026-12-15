"""
④ 대시보드
Streamlit으로 회사별 재무비율 추이, 이상 변동 계정, AI 감사 메모를 한 화면에 보여줍니다.

실행 방법:
    pip install streamlit
    streamlit run app.py

처음 열면 회계법인을 고르는 화면이 나와요.
주소 끝에 ?firm=광교 를 붙이면 그 법인 화면으로 바로 열려요.
"""

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from firms import FIRMS, MANUAL_NOTE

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
  .audit-chip.mine {{ background: #E0E7FF; color: #1E3A8A; font-weight: 700; }}
  /* 카드 높이를 똑같이 맞춰서 아래 버튼이 한 줄로 나란히 서게 함 (설명이 두 줄인 카드 기준) */
  .firm-card {{ border: 1px solid #E4E4DF; border-radius: 14px; padding: 18px 20px; margin-bottom: 8px;
               min-height: 170px; box-sizing: border-box; }}
  .firm-card h3 {{ margin: 0 0 6px; }}
  .firm-card p {{ margin: 0; color: #5A5F69; }}
  .manual-badge {{ display: inline-block; background: #FEF3C7; color: #92400E; border-radius: 6px;
                   padding: 2px 10px; font-size: 0.85rem; margin-bottom: 6px; }}

  /* ---------- 휴대폰 화면 (폭 640px 이하) ---------- */
  @media (max-width: 640px) {{
    .firm-card {{ min-height: 0; }}  /* 휴대폰은 카드가 세로로 쌓이니 높이 고정 안 함 */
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
def load(firm):
    folder = Path("data") / firm
    ratios = pd.read_csv(folder / "ratios.csv")
    anomalies = pd.read_csv(folder / "anomalies.csv")
    auditors = pd.read_csv(folder / "auditors.csv").fillna("")
    try:
        with open(folder / "ai_comments.json", encoding="utf-8") as f:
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


def choose_firm(key):
    st.query_params["firm"] = key


# 데이터 폴더가 준비된 법인만 보여줘요
available = [k for k in FIRMS if (Path("data") / k / "ratios.csv").exists()]
if not available:
    st.error("분석 데이터가 없어요. fetch_dart.py → analyze.py → ai_comment.py를 먼저 실행하세요.")
    st.stop()

# ---------------------------------------------------------------
# 시작 화면: 회계법인 선택
# ---------------------------------------------------------------
firm = st.query_params.get("firm")
if firm not in available:
    st.title("📊 감사 대상 기업 재무분석 대시보드")
    st.write("DART 공시 데이터로 감사 계획 단계의 분석적 검토를 재현한 개인 학습 프로젝트입니다. "
             "먼저 회계법인을 골라주세요.")
    per_row = 3  # 법인이 많아져도 카드가 너무 좁아지지 않게 한 줄에 3개씩
    cols = []
    for start in range(0, len(available), per_row):
        cols += st.columns(per_row)
    for col, key in zip(cols, available):
        info = FIRMS[key]
        listed, manual = info["companies"], info.get("manual", [])
        count = f"상장사 {len(listed)}곳" + (f" + 비상장 {len(manual)}곳" if manual else "")
        with col:
            st.markdown(f'<div class="firm-card"><h3>{info["name"]}</h3>'
                        f'<p>감사 대상 {count} · {", ".join(listed + manual)}</p></div>',
                        unsafe_allow_html=True)
            st.button(f"{info['name']} 보기", key=f"go-{key}", on_click=choose_firm, args=(key,), type="primary")
    st.caption("투자 판단이나 실제 감사 의견이 아닙니다.")
    st.stop()

info = FIRMS[firm]
ratios, anomalies, auditors, comments = load(firm)
companies = list(ratios["company"].unique())

# ---------------------------------------------------------------
# 사이드바
# ---------------------------------------------------------------
with st.sidebar:
    st.title("📊 재무분석 대시보드")
    st.caption(f"{info['name']} 감사 대상 기업 {len(companies)}곳의 최근 3개년 분석적 검토")
    st.markdown(
        "**대상 선정**  \n"
        f"{info['source']}\n\n"
        "**이상 변동 기준**  \n"
        "전년 대비 20% 이상 변동 **그리고** 변동액이 자산총계의 1% 이상인 개별 계정\n\n"
        "**데이터 출처**  \n"
        "DART 사업보고서 (연결 기준, 없으면 별도)"
        + (f"  \n{', '.join(info['manual'])}: {MANUAL_NOTE}" if info.get("manual") else "") + "\n\n"
        "**AI 감사 메모**  \n"
        "Claude가 작성한 초안이며, 원인은 가설입니다. 실제 판단은 주석·증빙 확인이 필요합니다."
    )

# ---------------------------------------------------------------
# 머리말: 회사명, 감사인 이력, 위험 수준
# ---------------------------------------------------------------
# 휴대폰에서는 사이드바가 접혀 있어서, 법인·회사 선택은 본문 맨 위에 둬요
top1, top2 = st.columns([1, 2])
with top1:
    picked = st.selectbox("회계법인", available, index=available.index(firm),
                          format_func=lambda k: FIRMS[k]["name"])
    if picked != firm:
        st.query_params["firm"] = picked
        st.rerun()
with top2:
    company = st.selectbox("회사 선택", companies)
r = ratios[ratios["company"] == company].sort_values("year")
latest, prev = r.iloc[-1], (r.iloc[-2] if len(r) > 1 else None)
comment = comments.get(company, {})

st.title(company)
is_manual = company in info.get("manual", [])
if is_manual:
    st.markdown(f'<span class="manual-badge">🗂 {MANUAL_NOTE}</span>', unsafe_allow_html=True)

# 감사인 이력: 화면 폭에 맞춰 자동으로 줄바꿈되는 '칩' 모양
aud = auditors[auditors["company"] == company].sort_values("year")
chips = []
for _, a in aud.iterrows():
    mine = info["keyword"] in str(a["auditor"])
    chips.append(f'<span class="audit-chip{" mine" if mine else ""}">'
                 f'{int(a["year"])} {"✅ " if mine else ""}{short_auditor(a["auditor"])} · {a["opinion"] or "-"}</span>')
st.markdown(f'<div class="audit-line">{"".join(chips)}</div>', unsafe_allow_html=True)

names = [short_auditor(x) for x in aud["auditor"]]
for i in range(1, len(names)):
    if names[i] != names[i - 1] and names[i - 1] != "정보 없음":
        st.info(f"🔄 {int(aud.iloc[i]['year'])}년 감사인 교체: {names[i - 1]} → {names[i]}"
                + (f" ({info['keyword']} 초도감사)" if info["keyword"] in names[i] else ""))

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
tab1, tab2, tab3, tab4 = st.tabs(["📈 추이", "🔍 이상 변동 계정", "📝 AI 감사 메모", f"🏢 {len(companies)}개사 비교"])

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
        view = view.astype({"증감률(%)": object}).fillna({"증감률(%)": "신규"})
        st.dataframe(view, hide_index=True)
        st.caption("자산총계 대비(%)가 클수록 재무제표에 미치는 영향이 큰 변동이에요. "
                   "'신규'는 전년에 0이던 계정이 새로 생긴 경우예요.")

with tab3:
    if not comment:
        st.write(f"AI 메모가 없어요. `python ai_comment.py {firm}`를 먼저 실행하세요.")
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
