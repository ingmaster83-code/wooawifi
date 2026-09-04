"""
fetch_wifi.py — 행정안전부_무료와이파이정보 조회서비스 (apis.data.go.kr/1741000/free_wifi_info/info)

공공데이터포털 오픈API 표준 응답 포맷(response.body.items) 사용.
API 활용신청(자동승인) 후 .env의 DATA_GO_KR_API_KEY로 호출.

사용법:
  python scripts/fetch_wifi.py            # 전체 수집
  python scripts/fetch_wifi.py --probe    # 첫 페이지만 가져와서 실제 필드명 확인(디버그용)
"""
import json
import os
import sys
import time
import argparse
import urllib.request
import urllib.parse
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent.parent
ENV_PATH = ROOT / ".env"
OUT = ROOT / "_rawdata" / "wifi_raw.json"

BASE = "https://apis.data.go.kr/1741000/free_wifi_info/info"


def load_key():
    key = os.environ.get("DATA_GO_KR_API_KEY")
    if key:
        return key
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            if line.startswith("DATA_GO_KR_API_KEY="):
                return line.strip().split("=", 1)[1]
    raise SystemExit("DATA_GO_KR_API_KEY 없음 — .env 파일 또는 환경변수로 설정하세요.")


def call(key, page_no, num_of_rows):
    params = {
        "serviceKey": key,
        "pageNo": str(page_no),
        "numOfRows": str(num_of_rows),
        "type": "json",
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode("utf-8", errors="replace")
    return json.loads(body)


def extract_items(data):
    """응답 포맷이 조금씩 다를 수 있어 여러 경로를 시도."""
    try:
        body = data["response"]["body"]
    except (KeyError, TypeError):
        # 혹시 최상위가 바로 body 형태이거나 리스트인 경우 대비
        if isinstance(data, list):
            return data, len(data)
        raise
    items = body.get("items")
    total = body.get("totalCount", 0)
    if items is None:
        return [], total
    if isinstance(items, dict):
        items = items.get("item", [])
        if isinstance(items, dict):
            items = [items]
    return items, total


def probe():
    key = load_key()
    data = call(key, 1, 5)
    print(json.dumps(data, ensure_ascii=False, indent=2)[:3000])
    items, total = extract_items(data)
    print(f"\n총 {total}건 / 이번 페이지 {len(items)}건")
    if items:
        print("\n첫 레코드 필드명:", list(items[0].keys()))


def fetch_all():
    key = load_key()
    num_of_rows = 1000  # API가 요청과 무관하게 페이지당 최대 100건만 주는 것으로 확인됨(2026-09-04) — 그래도 요청은 1000으로 유지
    page = 1
    total_items = []
    total_count = None
    seen_no_progress = 0

    while True:
        data = call(key, page, num_of_rows)
        items, total = extract_items(data)
        if total_count is None:
            total_count = total
            print(f"전체 {total_count}건 예상")
        if not items:
            break
        total_items.extend(items)
        print(f"page {page}: {len(items)}건 (누적 {len(total_items)}/{total_count})")
        if total_count and len(total_items) >= total_count:
            break
        page += 1
        time.sleep(0.15)
        if page > 2000:  # 안전장치(총 94,164건 기준 페이지당 100건이면 약 942페이지 예상)
            print("경고: 페이지 상한 도달, 중단")
            break

    return total_items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true", help="첫 페이지만 가져와서 실제 필드명 확인")
    args = ap.parse_args()

    if args.probe:
        probe()
        return

    items = fetch_all()

    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
            if len(items) < len(old) * 0.5:
                print(f"경고: 새 데이터({len(items)})가 기존({len(old)})의 50% 미만 — 저장 중단")
                return
        except Exception:
            pass

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    print(f"\n총 {len(items)}건 저장 → {OUT}")


if __name__ == "__main__":
    main()
