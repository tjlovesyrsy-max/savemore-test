#!/usr/bin/env python3
"""
보험협회 공시실 일일 자동 수집 스타터 스크립트 (crawler/fetch_disclosures.py)

대상 공시실:
  1) 손해보험협회 상품공시실: https://kpub.knia.or.kr/productDisc/lostHealth/lostHealthDisclosure.do
  2) 생명보험협회 상품공시실: https://pub.insure.or.kr/

주의 및 설계 원칙:
  - robots.txt 준수, 요청 간 딜레이(REQUEST_DELAY_SEC) 유지, 과도한 병렬 요청 금지
  - 두 협회 공시실의 상세 상품표·보험료 계산 결과는 대부분 동적 XHR/JS 렌더링을 사용하므로,
    정적 requests+BeautifulSoup 파서가 빈 결과를 반환할 경우 Playwright 훅(fetch_with_playwright)을
    활성화하여 실제 DOM 테이블 셀렉터를 점검·보완해야 합니다.
  - 본 스크립트는 출력 실패 시 기존 disclosures.json을 덮어쓰지 않고 안전하게 보존합니다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("[ERROR] requests, beautifulsoup4 패키지가 필요합니다: pip install requests beautifulsoup4", file=sys.stderr)
    sys.exit(1)

USER_AGENT = "Mozilla/5.0 (compatible; InsuranceDisclosureResearchBot/1.0; +https://github.com/)"
REQUEST_TIMEOUT = 15
REQUEST_DELAY_SEC = 1.5

KNIA_URL = "https://kpub.knia.or.kr/productDisc/lostHealth/lostHealthDisclosure.do"
KLIA_URL = "https://pub.insure.or.kr/"


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "ko-KR,ko;q=0.9"})
    return session


def fetch_knia_static(session: requests.Session) -> List[Dict[str, Any]]:
    """
    손해보험협회 실손의료보험 공시실 정적 HTML 탐색.
    NOTE: 실제 비교표는 JS/AJAX(.do) 호출로 로드되므로 운영 환경에서는
    DevTools Network 탭에서 JSON/HTML 엔드포인트를 확인하거나 Playwright를 사용하세요.
    """
    items: List[Dict[str, Any]] = []
    try:
        resp = session.get(KNIA_URL, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # TODO: 실제 공시실 테이블 DOM 구조 확인 후 셀렉터 조정
        rows = soup.select("table tbody tr")
        for idx, row in enumerate(rows[:50]):
            cols = [c.get_text(" ", strip=True) for c in row.select("td")]
            if len(cols) < 2:
                continue
            insurer, product_name = cols[0], cols[1]
            if not insurer or not product_name:
                continue
            items.append(
                {
                    "id": f"knia-live-{idx}",
                    "association": "손해보험",
                    "insurer": insurer,
                    "productName": product_name,
                    "category": "실손",
                    "renewalType": "갱신형",
                    "basePremium": 0,
                    "premiumBasis": "공시실 원문 확인 필요",
                    "keyHighlight": "손해보험협회 상품공시실 정적 파싱 항목",
                    "dataOrigin": "public_listed",
                    "sourceUrl": KNIA_URL,
                    "simProfile": {
                        "cancerGeneral": 0,
                        "cancerSimilar": 0,
                        "brainHemorrhage": 0,
                        "brainStroke": 0,
                        "brainCvd": 0,
                        "heartAmi": 0,
                        "heartIhd": 0,
                        "silson": True,
                        "silsonNote": "급여 80% / 비급여 70% 보상 (가입세대별 약관 확인 필수)",
                        "surgeryUnit": 0,
                    },
                }
            )
    except Exception as exc:
        print(f"[WARN] KNIA 정적 수집 실패 ({KNIA_URL}): {exc}", file=sys.stderr)
    return items


def fetch_klia_static(session: requests.Session) -> List[Dict[str, Any]]:
    """
    생명보험협회 상품공시실 정적 HTML 탐색.
    NOTE: pub.insure.or.kr는 iframe/JS 기반 동적 조회 화면이 많으므로
    상세 상품목록 수집 시 Playwright 렌더링 훅 사용을 권장합니다.
    """
    items: List[Dict[str, Any]] = []
    try:
        resp = session.get(KLIA_URL, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # TODO: 실제 공시실 상품목록 셀렉터 확인 후 조정
        rows = soup.select("table tbody tr")
        for idx, row in enumerate(rows[:50]):
            cols = [c.get_text(" ", strip=True) for c in row.select("td")]
            if len(cols) < 2:
                continue
            insurer, product_name = cols[0], cols[1]
            if not insurer or not product_name:
                continue
            items.append(
                {
                    "id": f"klia-live-{idx}",
                    "association": "생명보험",
                    "insurer": insurer,
                    "productName": product_name,
                    "category": "종합",
                    "renewalType": "비갱신",
                    "basePremium": 0,
                    "premiumBasis": "공시실 원문 확인 필요",
                    "keyHighlight": "생명보험협회 상품공시실 정적 파싱 항목",
                    "dataOrigin": "public_listed",
                    "sourceUrl": KLIA_URL,
                    "simProfile": {
                        "cancerGeneral": 0,
                        "cancerSimilar": 0,
                        "brainHemorrhage": 0,
                        "brainStroke": 0,
                        "brainCvd": 0,
                        "heartAmi": 0,
                        "heartIhd": 0,
                        "silson": False,
                        "silsonNote": "",
                        "surgeryUnit": 0,
                    },
                }
            )
    except Exception as exc:
        print(f"[WARN] KLIA 정적 수집 실패 ({KLIA_URL}): {exc}", file=sys.stderr)
    return items


def fetch_with_playwright(url: str) -> List[Dict[str, Any]]:
    """
    [옵션 훅] JS 렌더링이 필요한 공시실 테이블 수집용.
    사용 전 설치:
      pip install playwright && playwright install chromium
    """
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError:
        print("[INFO] Playwright 미설치 - 정적 모드만 실행합니다.", file=sys.stderr)
        return []

    results: List[Dict[str, Any]] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=USER_AGENT)
        page.goto(url, wait_until="networkidle", timeout=30000)
        # TODO: 조회 버튼 클릭 및 결과 테이블 대기 로직 추가
        _ = page.content()
        browser.close()
    return results


def build_payload(products: List[Dict[str, Any]], mode: str) -> Dict[str, Any]:
    now_kst = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
    return {
        "meta": {
            "schemaVersion": "1.0.0",
            "lastUpdated": now_kst,
            "schedule": "매일 오전 06:00 KST (UTC 21:00, GitHub Actions cron)",
            "mode": mode,
            "disclaimer": "자동 수집 결과는 공개 공시실 기준이며, 실제 보험료·약관·면책 조건은 가입설계서에서 반드시 재확인하세요.",
            "sources": [
                {"name": "손해보험협회 상품공시실", "url": KNIA_URL, "accessStatus": "configured"},
                {"name": "생명보험협회 상품공시실", "url": KLIA_URL, "accessStatus": "configured"},
            ],
            "totalCount": len(products),
        },
        "products": products,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="보험협회 공시실 상품 데이터 수집기")
    parser.add_argument("--output", default="disclosures.json", help="출력 JSON 경로")
    parser.add_argument("--use-playwright", action="store_true", help="JS 렌더링 수집 훅 시도")
    args = parser.parse_args()

    out_path = Path(args.output)
    session = make_session()

    products: List[Dict[str, Any]] = []
    products.extend(fetch_knia_static(session))
    time.sleep(REQUEST_DELAY_SEC)
    products.extend(fetch_klia_static(session))

    if args.use_playwright and not products:
        products.extend(fetch_with_playwright(KNIA_URL))
        time.sleep(REQUEST_DELAY_SEC)
        products.extend(fetch_with_playwright(KLIA_URL))

    if not products:
        if out_path.exists():
            print(f"[INFO] 신규 정적 수집 0건 - 기존 {out_path} 파일을 보존합니다.")
            return 0
        payload = build_payload([], mode="empty_requires_playwright_selector")
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[INFO] 빈 스키마 생성 완료: {out_path}")
        return 0

    payload = build_payload(products, mode="live_crawled")
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] {len(products)}건 저장 완료 -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
