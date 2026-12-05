"""
① DART 데이터 가져오기
OpenDART API로 기업별 감사인·감사의견과 3개년 재무제표를 가져와 data 폴더에 저장합니다.

실행 방법:
    pip install -r requirements.txt
    python fetch_dart.py

.env 파일에 필요한 값:
    DART_API_KEY=오픈다트_인증키
"""

import io
import os
import time
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------
# 설정: 분석할 회사와 연도
# 한울회계법인 사업보고서(2026.06.30)의 연결재무제표 감사실적 명단에서 고른 회사들
# ---------------------------------------------------------------
COMPANIES = ["롯데관광개발", "아스트", "파크시스템스", "메디포스트", "동화약품"]
YEARS = [2023, 2024, 2025]
TARGET_AUDITOR = "한울"          # 감사인 이름에 이 글자가 들어가면 한울이 감사한 것으로 판단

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


def main():
    if not API_KEY:
        print("[오류] .env 파일에 DART_API_KEY가 없어요.")
        return
    DATA_DIR.mkdir(exist_ok=True)

    corps = load_corp_codes()
    auditors, financials = [], []

    for name in COMPANIES:
        match = corps[corps["corp_name"] == name]
        if match.empty:
            print(f"[건너뜀] '{name}'을(를) DART 상장사 목록에서 찾지 못했어요. 이름을 확인하세요.")
            continue
        corp_code = match.iloc[0]["corp_code"]
        print(f"\n■ {name} (고유번호 {corp_code})")

        for year in YEARS:
            auditor, opinion = get_auditor(corp_code, year)
            is_target = TARGET_AUDITOR in auditor
            auditors.append({"company": name, "year": year, "auditor": auditor,
                             "opinion": opinion, "is_hanul": is_target})

            fs_div, rows = get_financials(corp_code, year)
            for r in rows:
                financials.append({
                    "company": name, "year": year, "fs_div": fs_div,
                    "statement": r.get("sj_div"),        # BS 재무상태표, IS/CIS 손익, CF 현금흐름
                    "account_id": r.get("account_id"),
                    "account_nm": (r.get("account_nm") or "").strip(),
                    "amount": to_number(r.get("thstrm_amount")),
                })

            mark = "✅ 한울" if is_target else "  "
            fs_text = {"CFS": "연결", "OFS": "별도"}.get(fs_div, "재무제표 없음")
            print(f"  {year}년  감사인: {auditor or '(정보 없음)':<14} 의견: {opinion or '-':<4} "
                  f"{mark}  | {fs_text} 계정 {len(rows)}개")

    pd.DataFrame(auditors).to_csv(DATA_DIR / "auditors.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(financials).to_csv(DATA_DIR / "financials.csv", index=False, encoding="utf-8-sig")
    print(f"\n저장 완료 → data/auditors.csv, data/financials.csv (계정 {len(financials):,}줄)")


if __name__ == "__main__":
    main()
