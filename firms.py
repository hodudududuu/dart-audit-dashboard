"""
회계법인별 설정
법인을 추가하려면 아래에 한 덩어리를 더 쓰면 돼요.
- keyword  : DART 감사인 이름에 이 글자가 있으면 그 법인이 감사한 것으로 표시
- companies: 분석할 상장사 (DART에 등록된 정확한 이름) → OpenDART에서 자동으로 가져와요
- manual   : 비상장사처럼 API로 못 가져오는 회사 → 감사보고서 숫자를 직접 옮긴 파일을 읽어요
             파일 위치: manual/<법인>/<회사>_재무제표.csv, manual/<법인>/<회사>_감사인.csv
- source   : 회사를 고른 근거 자료
"""

FIRMS = {
    "한울": {
        "name": "한울회계법인",
        "keyword": "한울",
        "companies": ["롯데관광개발", "아스트", "파크시스템스", "메디포스트", "동화약품"],
        "source": "한울회계법인 사업보고서(2026.06.30) 연결재무제표 감사실적",
    },
    "광교": {
        "name": "광교회계법인",
        "keyword": "광교",
        "companies": ["신성통상", "세진중공업", "서울옥션", "코스맥스엔비티", "아이씨티케이"],
        "manual": ["명륜당"],
        "source": "광교회계법인 사업보고서(2026.06.30) 연결재무제표 감사실적 "
                  "(명륜당은 비상장사로 감사보고서 수치를 직접 입력)",
    },
    "삼덕": {
        "name": "삼덕회계법인",
        "keyword": "삼덕",
        "companies": ["루닛", "화신", "알비더블유", "LK삼양", "비아이매트릭스"],
        "source": "각 회사 감사보고서·외부감사인 선임 공고에서 삼덕회계법인이 감사인인 상장사를 찾아 선정",
    },
    "신한": {
        "name": "신한회계법인",
        "keyword": "신한",
        "companies": ["YTN", "엔젤로보틱스", "아이패밀리에스씨", "휴스틸", "DRB동일"],
        "source": "find_clients.py로 상장사 전체의 2025 사업연도 감사인을 DART에서 조회해 선정",
    },
    "한미": {
        "name": "한미회계법인",
        "keyword": "한미",
        "companies": ["에스앤에스텍", "조비", "휴마시스", "세원정공", "한국정보공학"],
        "source": "find_clients.py로 상장사 전체의 2025 사업연도 감사인을 DART에서 조회해 선정",
    },
    "동현": {
        "name": "동현회계법인",
        "keyword": "동현",
        "companies": ["퍼스텍", "대한방직", "케어젠", "한국알콜", "브이씨"],
        "source": "find_clients.py로 상장사 전체의 2025 사업연도 감사인을 DART에서 조회해 선정",
    },
}

# 수기 입력 회사가 어떤 기준의 숫자인지 화면에 보여줄 문구
MANUAL_NOTE = "비상장사 · DART 감사보고서(별도) 수치를 직접 입력"


def pick_firms(argv):
    """명령어 뒤에 법인 이름을 쓰면 그 법인만, 안 쓰면 전체를 처리해요.
    예) python fetch_dart.py 광교"""
    names = argv[1:] or list(FIRMS)
    unknown = [n for n in names if n not in FIRMS]
    if unknown:
        raise SystemExit(f"[오류] 모르는 법인 이름: {', '.join(unknown)} (가능: {', '.join(FIRMS)})")
    return names
