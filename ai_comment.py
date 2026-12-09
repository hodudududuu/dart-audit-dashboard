"""
③ AI 감사 코멘트
재무비율·이상 변동 계정·감사인 정보를 Claude에게 보내
'감사 계획 단계의 분석적 검토 메모'를 회사별로 작성합니다.

실행 방법:
    python ai_comment.py          # 모든 법인
    python ai_comment.py 광교     # 광교회계법인만

결과:
    data/<법인>/ai_comments.json
"""

import json
import os
import re
import sys

import pandas as pd
from anthropic import Anthropic
from dotenv import load_dotenv

from firms import FIRMS, MANUAL_NOTE, pick_firms

load_dotenv()

MODEL = "claude-sonnet-5-5"
DATA = "data"

PROMPT = """당신은 회계법인 감사팀의 시니어 회계사입니다.
아래는 {company}의 최근 3개년 재무 데이터 요약입니다 (출처: {basis}, 금액 단위 억원).
감사 계획 단계에서 수습 회계사가 참고할 '분석적 검토 메모'를 작성하세요.

[감사인 이력]
{auditors}

[주요 재무비율]
{ratios}

[전년 대비 이상 변동 계정] (전년 대비 20% 이상 변동 & 변동액이 자산총계의 1% 이상, 증감률 '신규'는 전년에 없던 계정)
{anomalies}

[작성 규칙]
- 위 데이터에 있는 숫자만 사용하고, 데이터에 없는 사실(사업 내용, 사건, 거래)은 단정하지 마세요.
- 변동 원인은 반드시 '가능성 있는 원인(가설)'으로 표현하고, 무엇으로 확인해야 하는지 함께 쓰세요.
- 감사 절차는 실제 현장에서 수행하는 구체적인 절차로 쓰세요 (예: 조회서 발송, 계약서·세금계산서 대사, 기간귀속(cut-off) 테스트, 주석 검토, 차입약정 검토 등).
- 신입 회계사도 이해할 수 있게 쉽고 간결하게 쓰세요.

[출력 형식] 아래 JSON만 출력하세요. 다른 말은 쓰지 마세요.
{{
  "overview": "회사 재무 흐름 요약 2~3문장",
  "risk_level": "높음 | 보통 | 낮음",
  "risk_reason": "위험 수준 판단 근거 1문장",
  "focus_areas": [
    {{
      "account": "계정명",
      "observation": "데이터로 확인된 변동 (숫자 포함) 1문장",
      "hypotheses": ["가능성 있는 원인 1", "가능성 있는 원인 2"],
      "procedures": ["감사 절차 1", "감사 절차 2", "감사 절차 3"]
    }}
  ],
  "questions_for_management": ["경영진에게 물어볼 질문 1", "질문 2", "질문 3"],
  "first_year_audit_note": "감사인이 최근에 바뀐 경우 초도감사 유의사항 1~2문장, 해당 없으면 빈 문자열"
}}
focus_areas는 중요한 순서로 3~4개만 고르세요."""


def table(df):
    return df.to_string(index=False) if not df.empty else "(해당 없음)"


def extract_json(text):
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("답변에서 JSON을 찾지 못했어요:\n" + text[:500])
    return json.loads(match.group(0))


def run_firm(key, client):
    folder = f"{DATA}/{key}"
    print(f"\n========== {FIRMS[key]['name']} ==========")
    try:
        auditors = pd.read_csv(f"{folder}/auditors.csv")
        ratios = pd.read_csv(f"{folder}/ratios.csv")
        anomalies = pd.read_csv(f"{folder}/anomalies.csv")
    except FileNotFoundError:
        print(f"[건너뜀] {folder}에 분석 파일이 없어요. fetch_dart.py와 analyze.py를 먼저 실행하세요.")
        return 0, 0

    results, total_in, total_out = {}, 0, 0
    for company in ratios["company"].unique():
        print(f"■ {company} 분석 중...")
        aud = auditors[auditors["company"] == company][["year", "auditor", "opinion"]]
        rat = ratios[ratios["company"] == company].drop(columns="company")
        ano = (anomalies[anomalies["company"] == company]
               .drop(columns="company")
               .groupby("year", group_keys=False).head(8)) if not anomalies.empty else anomalies
        if not ano.empty:
            ano = ano.astype({"증감률(%)": object}).fillna({"증감률(%)": "신규"})
        manual = company in FIRMS[key].get("manual", [])
        basis = f"{MANUAL_NOTE}" if manual else "DART 사업보고서, 연결 기준(없으면 별도)"

        response = client.messages.create(
            model=MODEL,
            max_tokens=16000,
            messages=[{"role": "user", "content": PROMPT.format(
                company=company, basis=basis, auditors=table(aud), ratios=table(rat), anomalies=table(ano))}],
        )
        text = "".join(b.text for b in response.content if b.type == "text")
        comment = extract_json(text)
        comment["auditors"] = aud.fillna("").to_dict("records")
        results[company] = comment
        total_in += response.usage.input_tokens
        total_out += response.usage.output_tokens

        print(f"  위험 수준: {comment.get('risk_level')} - {comment.get('risk_reason')}")
        for f in comment.get("focus_areas", []):
            print(f"  · {f.get('account')}: {f.get('observation')}")
        print()

    with open(f"{folder}/ai_comments.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"저장 완료 → {folder}/ai_comments.json")
    return total_in, total_out


def main():
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("[오류] .env 파일에 ANTHROPIC_API_KEY가 없어요.")
        return
    client = Anthropic()
    total_in = total_out = 0
    for key in pick_firms(sys.argv):
        i, o = run_firm(key, client)
        total_in += i
        total_out += o
    print(f"\n사용 토큰: 입력 {total_in:,} / 출력 {total_out:,}")


if __name__ == "__main__":
    main()
