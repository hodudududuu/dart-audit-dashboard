"""
② 재무비율 계산 + 이상 변동 계정 찾기
data/financials.csv를 읽어 회사·연도별 재무비율과
'감사인이라면 먼저 들여다볼' 전년 대비 큰 변동 계정을 뽑습니다.

실행 방법:
    python analyze.py          # 모든 법인
    python analyze.py 광교     # 광교회계법인만

결과 (법인별 폴더):
    data/<법인>/ratios.csv     회사·연도별 주요 재무비율
    data/<법인>/anomalies.csv  전년 대비 크게 변한 계정 목록
"""

import re
import sys

import pandas as pd

from firms import FIRMS, pick_firms

DATA = "data"

# ---------------------------------------------------------------
# 분석 기준 (감사의 '중요성' 개념을 단순화한 것)
# ---------------------------------------------------------------
CHANGE_PCT = 0.20        # 전년 대비 20% 이상 변했고
MATERIALITY = 0.01       # 변동 금액이 그해 자산총계의 1% 이상이면 '이상 변동'으로 표시
FIRST_YEAR = 2023        # 화면에 보여줄 첫 해. 그 전 해 숫자가 있으면 비교용으로만 써요 (예: 명륜당 2022)

# 합계·소계, 기타포괄손익 항목, 이익잉여금(순이익의 결과)은 이상 변동 목록에서 빼요
# (개별 영업 계정을 봐야 원인을 찾을 수 있어서)
SUBTOTAL = re.compile(r"총계|합계|^유동자산$|^비유동자산$|^유동부채$|^비유동부채$|^자본$|^부채$|매출총|영업이익|영업손실|"
                      r"법인세비용차감전|순이익|순손실|순손익|포괄손익|지배기업|비지배|주당|"
                      r"재분류|재평가|기타포괄|이익잉여금|결손금")

# 주요 항목을 찾는 규칙: (표준 계정ID 후보, 계정명 후보, 찾을 재무제표)
# 회사마다 계정 이름이 달라서 ID로 먼저 찾고, 없으면 이름으로 찾아요.
BS, PL, CF = ["BS"], ["IS", "CIS"], ["CF"]
ITEMS = {
    "자산총계":     (["ifrs-full_Assets"], ["자산총계"], BS),
    "유동자산":     (["ifrs-full_CurrentAssets"], ["유동자산"], BS),
    "부채총계":     (["ifrs-full_Liabilities"], ["부채총계"], BS),
    "유동부채":     (["ifrs-full_CurrentLiabilities"], ["유동부채"], BS),
    "자본총계":     (["ifrs-full_Equity"], ["자본총계"], BS),
    "현금":         (["ifrs-full_CashAndCashEquivalents"], ["현금및현금성자산"], BS),
    "매출채권":     (["dart_ShortTermTradeReceivable", "ifrs-full_CurrentTradeReceivables",
                      "ifrs-full_TradeAndOtherCurrentReceivables"],
                     ["매출채권", "매출채권및기타채권", "매출채권 및 기타채권"], BS),
    "재고자산":     (["ifrs-full_Inventories"], ["재고자산"], BS),
    "매출액":       (["ifrs-full_Revenue"], ["매출액", "수익(매출액)", "영업수익", "매출"], PL),
    "매출원가":     (["ifrs-full_CostOfSales"], ["매출원가", "영업비용"], PL),
    "영업이익":     (["dart_OperatingIncomeLoss"], ["영업이익", "영업이익(손실)", "영업손실"], PL),
    "당기순이익":   (["ifrs-full_ProfitLoss"], ["당기순이익", "당기순이익(손실)", "당기순손실", "당기순손익"], PL),
    "영업현금흐름": (["ifrs-full_CashFlowsFromUsedInOperatingActivities"],
                     ["영업활동현금흐름", "영업활동으로 인한 현금흐름", "영업활동으로인한현금흐름"], CF),
}


def pick(df, ids, names, statements):
    """조건에 맞는 첫 번째 계정의 금액을 돌려줘요. 못 찾으면 None."""
    rows = df[df["statement"].isin(statements)]
    for statement in statements:                       # IS를 CIS보다 먼저 보는 식으로 순서대로
        part = rows[rows["statement"] == statement]
        hit = part[part["account_id"].isin(ids)]
        if hit.empty:
            clean = part["account_nm"].str.replace(" ", "")
            hit = part[clean.isin([n.replace(" ", "") for n in names])]
        hit = hit.dropna(subset=["amount"])
        if not hit.empty:
            return float(hit.iloc[0]["amount"])
    return None


def ratio(a, b, scale=1.0):
    """나눗셈을 안전하게. 값이 없거나 0으로 나누면 None."""
    if a is None or b in (None, 0):
        return None
    return round(a / b * scale, 1)


def growth(now, before):
    if now is None or before in (None, 0):
        return None
    return round((now - before) / abs(before) * 100, 1)


def build_ratios(fin):
    items = []
    for (company, year), df in fin.groupby(["company", "year"]):
        row = {"company": company, "year": year}
        for key, (ids, names, statements) in ITEMS.items():
            row[key] = pick(df, ids, names, statements)
        items.append(row)
    t = pd.DataFrame(items).sort_values(["company", "year"])

    out = []
    for company, g in t.groupby("company"):
        prev = None
        for _, r in g.iterrows():
            out.append({
                "company": company,
                "year": int(r["year"]),
                "매출액(억원)": None if r["매출액"] is None else round(r["매출액"] / 1e8, 1),
                "매출성장률(%)": growth(r["매출액"], prev["매출액"]) if prev is not None else None,
                "영업이익률(%)": ratio(r["영업이익"], r["매출액"], 100),
                "순이익률(%)": ratio(r["당기순이익"], r["매출액"], 100),
                "ROE(%)": ratio(r["당기순이익"], r["자본총계"], 100),
                "부채비율(%)": ratio(r["부채총계"], r["자본총계"], 100),
                "유동비율(%)": ratio(r["유동자산"], r["유동부채"], 100),
                "매출채권회전일수": ratio(r["매출채권"], r["매출액"], 365),
                "재고자산회전일수": ratio(r["재고자산"], r["매출원가"], 365),
                "영업현금흐름/순이익(배)": ratio(r["영업현금흐름"], r["당기순이익"]),
            })
            prev = r
    return pd.DataFrame(out), t


def find_anomalies(fin, totals):
    """전년 대비 많이 변했고(CHANGE_PCT) 금액도 큰(MATERIALITY) 계정을 찾아요."""
    fin = fin.copy()
    fin["구분"] = fin["statement"].map({"BS": "재무상태표", "IS": "손익계산서", "CIS": "손익계산서"})
    fin = fin.dropna(subset=["구분", "amount"])
    fin = fin[~fin["account_nm"].str.replace(" ", "").str.contains(SUBTOTAL)]
    # 같은 계정을 묶는 기준: 표준 계정ID가 있으면 ID, 없으면 계정명
    standard = fin["account_id"].str.startswith(("ifrs", "dart"))
    fin["key"] = fin["account_id"].where(standard, fin["account_nm"].str.replace(" ", ""))
    # 손익계산서와 포괄손익계산서에 같은 계정이 두 번 나오는 경우 하나만 남겨요
    fin = fin.drop_duplicates(subset=["company", "year", "구분", "key"])

    assets = totals.set_index(["company", "year"])["자산총계"]
    result = []
    for (company, gubun, _), g in fin.groupby(["company", "구분", "key"]):
        g = g.sort_values("year")
        account = g["account_nm"].iloc[-1]
        values = dict(zip(g["year"], g["amount"]))
        for year in sorted(values):
            before = values.get(year - 1)
            now = values[year]
            if before is None:
                continue
            change = now - before
            base = assets.get((company, year))
            if base is None or pd.isna(base):
                continue
            if before == 0:
                # 전년에 0이던 계정이 새로 생긴 경우: 증감률은 계산할 수 없으니 '신규'로 표시
                pct = None
                flagged = abs(change) >= base * MATERIALITY
            else:
                pct = change / abs(before)
                flagged = abs(pct) >= CHANGE_PCT and abs(change) >= base * MATERIALITY
            if flagged:
                result.append({
                    "company": company, "year": int(year), "구분": gubun, "계정": account,
                    "전기(억원)": round(before / 1e8, 1), "당기(억원)": round(now / 1e8, 1),
                    "증감(억원)": round(change / 1e8, 1),
                    "증감률(%)": None if pct is None else round(pct * 100, 1),
                    "자산총계 대비(%)": round(abs(change) / base * 100, 1),
                })
    df = pd.DataFrame(result)
    if not df.empty:
        df = df.sort_values(["company", "year", "자산총계 대비(%)"], ascending=[True, False, False])
    return df


def run_firm(key):
    folder = f"{DATA}/{key}"
    print(f"\n========== {FIRMS[key]['name']} ==========")
    try:
        fin = pd.read_csv(f"{folder}/financials.csv")
    except FileNotFoundError:
        print(f"[건너뜀] {folder}/financials.csv가 없어요. fetch_dart.py {key}를 먼저 실행하세요.")
        return
    fin["amount"] = pd.to_numeric(fin["amount"], errors="coerce")
    fin["account_nm"] = fin["account_nm"].fillna("").astype(str).str.strip()
    fin["account_id"] = fin["account_id"].fillna("").astype(str)

    ratios, totals = build_ratios(fin)
    anomalies = find_anomalies(fin, totals)
    # 비교용으로만 넣은 이전 해(예: 2022)는 결과에서 빼요
    ratios = ratios[ratios["year"] >= FIRST_YEAR]
    totals = totals[totals["year"] >= FIRST_YEAR]
    if not anomalies.empty:
        anomalies = anomalies[anomalies["year"] >= FIRST_YEAR]

    ratios.to_csv(f"{folder}/ratios.csv", index=False, encoding="utf-8-sig")
    anomalies.to_csv(f"{folder}/anomalies.csv", index=False, encoding="utf-8-sig")

    # 못 찾은 항목이 있으면 알려줘요 (계정명 규칙을 보완할 때 참고)
    missing = totals.melt(id_vars=["company", "year"]).query("value.isna()", engine="python")
    if not missing.empty:
        print("[참고] 아래 항목은 계정을 찾지 못했어요 (비율 일부가 비어 있을 수 있어요):")
        for (c, v), g in missing.groupby(["company", "variable"]):
            print(f"  - {c}: {v} ({', '.join(str(y) for y in g['year'])})")
        print()

    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    print("■ 주요 재무비율")
    print(ratios.to_string(index=False))
    print(f"\n■ 이상 변동 계정 (전년 대비 {int(CHANGE_PCT*100)}% 이상 & 자산총계의 {int(MATERIALITY*100)}% 이상)")
    if anomalies.empty:
        print("  해당 없음")
    else:
        for company, g in anomalies.groupby("company"):
            latest = g[g["year"] == g["year"].max()].head(5)
            print(f"\n[{company}] {latest['year'].iloc[0]}년 상위 {len(latest)}개 (전체 {len(g)}건)")
            for _, r in latest.iterrows():
                pct = "신규" if pd.isna(r["증감률(%)"]) else f"{r['증감률(%)']:+}%"
                print(f"  - {r['구분']} {r['계정']}: {r['전기(억원)']:,} → {r['당기(억원)']:,}억 "
                      f"({pct}, 자산 대비 {r['자산총계 대비(%)']}%)")
    print(f"\n저장 완료 → {folder}/ratios.csv, anomalies.csv")


def main():
    for key in pick_firms(sys.argv):
        run_firm(key)


if __name__ == "__main__":
    main()
