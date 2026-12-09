"""
① DART 데이터 가져오기
OpenDART API로 기업별 감사인·감사의견과 3개년 재무제표를 가져와 data 폴더에 저장합니다.
firms.py에 manual로 적은 비상장사는 manual/<법인>/ 폴더의 수기 입력 파일을 함께 합칩니다.

실행 방법:
    pip install -r requirements.txt
    python fetch_dart.py          # firms.py의 모든 법인
    python fetch_dart.py 광교     # 광교회계법인만

.env 파일에 필요한 값:
    DART_API_KEY=오픈다트_인증키
"""

import io
import os
import sys
import time
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

from firms import FIRMS, pick_firms

load_dotenv()

# 분석할 회사와 법인은 firms.py에서 정해요
YEARS = [2023, 2024, 2025]

API = "https://opendart.fss.or.kr/api"
REPORT_CODE = "11011"            # 사업보고서(연간)
DATA_DIR = Path("data")
API_KEY = os.getenv("DART_API_KEY")

# DART 응답 상태 코드 설명 (자주 나오는 것만)
STATUS = {
    "000": "정상",
    "010": "등록되지 않은 키예요. .env의 DART_API_KEY를 확인하세요.",
    "011": "사용할 수 없는 키예요.",
    "013": "조회된 데이터가 없어요.",
    "020": "하루 요청 한도를 넘었어요. 내일 다시 실행하세요.",
    "100": "요청 값이 잘못됐어요.",
}


def call(endpoint, **params):
    """DART API를 호출하고 결과 목록(list)을 돌려줘요. 데이터가 없으면 빈 목록."""
    params["crtfc_key"] = API_KEY
    res = requests.get(f"{API}/{endpoint}", params=params, timeout=30)
    res.raise_for_status()
    body = res.json()
    status = body.get("status")
    time.sleep(0.3)  # 서버에 부담을 주지 않도록 잠깐 쉬어요
    if status == "000":
        return body.get("list", [])
    if status == "013":
        return []
    raise RuntimeError(f"[DART 오류 {status}] {STATUS.get(status, body.get('message'))}")


def load_corp_codes():
    """회사 이름 → DART 고유번호(corp_code) 표를 만들어요. 처음 한 번만 내려받고 파일로 저장해요."""
    cache = DATA_DIR / "corp_codes.csv"
    if cache.exists():
        return pd.read_csv(cache, dtype=str)

    print("DART 회사 목록을 내려받는 중... (처음 한 번만)")
    res = requests.get(f"{API}/corpCode.xml", params={"crtfc_key": API_KEY}, timeout=60)
    res.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(res.content)) as z:
        root = ET.fromstring(z.read(z.namelist()[0]))

    rows = [{
        "corp_code": item.findtext("corp_code"),
        "corp_name": item.findtext("corp_name"),
        "stock_code": (item.findtext("stock_code") or "").strip(),
    } for item in root.iter("list")]
    df = pd.DataFrame(rows)
    df = df[df["stock_code"] != ""]           # 상장사만 남겨요
    df.to_csv(cache, index=False)
    return df


def to_number(text):
    """'1,234,567' 또는 '-1,234' 같은 글자를 숫자로 바꿔요. 비어 있으면 None."""
    text = (text or "").replace(",", "").strip()
    if text in ("", "-"):
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def get_auditor(corp_code, year):
    """해당 연도 사업보고서에 적힌 당기 감사인과 감사의견을 가져와요."""
    rows = call("accnutAdtorNmNdAdtOpinion.json",
                corp_code=corp_code, bsns_year=year, reprt_code=REPORT_CODE)
    for r in rows:
        if "당기" in (r.get("bsns_year") or ""):
            return r.get("adtor", ""), r.get("adt_opinion", "")
    if rows:  # '당기' 표시가 없으면 첫 줄을 사용
        return rows[0].get("adtor", ""), rows[0].get("adt_opinion", "")
    return "", ""


def get_financials(corp_code, year):
    """해당 연도 재무제표 전체 계정을 가져와요. 연결(CFS)이 없으면 별도(OFS)로 가져와요."""
    for fs_div in ("CFS", "OFS"):
        rows = call("fnlttSinglAcntAll.json", corp_code=corp_code, bsns_year=year,
                    reprt_code=REPORT_CODE, fs_div=fs_div)
        if rows:
            return fs_div, rows
    return None, []


def run_firm(key, corps):
    """법인 하나의 회사들을 처리해서 data/<법인>/ 폴더에 저장해요."""
    firm = FIRMS[key]
    out_dir = DATA_DIR / key
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"\n========== {firm['name']} ==========")
    auditors, financials = [], []

    for name in firm["companies"]:
        match = corps[corps["corp_name"] == name]
        if match.empty:
            print(f"[건너뜀] '{name}'을(를) DART 상장사 목록에서 찾지 못했어요. 이름을 확인하세요.")
            continue
        corp_code = match.iloc[0]["corp_code"]
        print(f"\n■ {name} (고유번호 {corp_code})")

        for year in YEARS:
            auditor, opinion = get_auditor(corp_code, year)
            is_target = firm["keyword"] in auditor
            auditors.append({"company": name, "year": year, "auditor": auditor,
                             "opinion": opinion, "is_target": is_target})

            fs_div, rows = get_financials(corp_code, year)
            for r in rows:
                financials.append({
                    "company": name, "year": year, "fs_div": fs_div,
                    "statement": r.get("sj_div"),        # BS 재무상태표, IS/CIS 손익, CF 현금흐름
                    "account_id": r.get("account_id"),
                    "account_nm": (r.get("account_nm") or "").strip(),
                    "amount": to_number(r.get("thstrm_amount")),
                })

            mark = f"✅ {firm['keyword']}" if is_target else "  "
            fs_text = {"CFS": "연결", "OFS": "별도"}.get(fs_div, "재무제표 없음")
            print(f"  {year}년  감사인: {auditor or '(정보 없음)':<14} 의견: {opinion or '-':<4} "
                  f"{mark}  | {fs_text} 계정 {len(rows)}개")

    auditors_df = pd.DataFrame(auditors)
    financials_df = pd.DataFrame(financials)

    # 비상장사 등 수기 입력 회사를 합쳐요
    for name in firm.get("manual", []):
        m_fin, m_aud = load_manual(key, name, firm["keyword"])
        if m_fin is None:
            continue
        financials_df = pd.concat([financials_df, m_fin], ignore_index=True)
        auditors_df = pd.concat([auditors_df, m_aud], ignore_index=True)

    auditors_df.to_csv(out_dir / "auditors.csv", index=False, encoding="utf-8-sig")
    financials_df.to_csv(out_dir / "financials.csv", index=False, encoding="utf-8-sig")
    print(f"\n저장 완료 → {out_dir}/auditors.csv, financials.csv (계정 {len(financials_df):,}줄)")


def load_manual(key, name, keyword):
    """manual/<법인>/ 폴더에 직접 입력한 감사보고서 숫자를 읽어요."""
    folder = Path("manual") / key
    fin_path, aud_path = folder / f"{name}_재무제표.csv", folder / f"{name}_감사인.csv"
    if not fin_path.exists() or not aud_path.exists():
        print(f"[건너뜀] {name}: {fin_path} 또는 {aud_path} 파일이 없어요.")
        return None, None
    fin = pd.read_csv(fin_path)
    aud = pd.read_csv(aud_path)
    aud["is_target"] = aud["auditor"].astype(str).str.contains(keyword)
    print(f"\n■ {name} (수기 입력 · 감사보고서 별도 기준)")
    for _, a in aud.sort_values("year").iterrows():
        mark = f"✅ {keyword}" if a["is_target"] else "  "
        n = len(fin[fin["year"] == a["year"]])
        print(f"  {a['year']}년  감사인: {a['auditor']:<14} 의견: {a['opinion']:<4} {mark}  | 별도 계정 {n}개")
    return fin, aud


def main():
    if not API_KEY:
        print("[오류] .env 파일에 DART_API_KEY가 없어요.")
        return
    keys = pick_firms(sys.argv)
    DATA_DIR.mkdir(exist_ok=True)
    corps = load_corp_codes()
    for key in keys:
        run_firm(key, corps)


if __name__ == "__main__":
    main()
