#!/usr/bin/env python3
"""
process_data.py - 원본 와이파이 데이터를 Jekyll 페이지 생성용 JSON으로 가공 (시도별 분할)

입력: _rawdata/wifi_raw.json (fetch_wifi.py로 생성, 약 94,164건 — API 실시간 기준)
출력: _rawdata/wifi_{도}.json x17 (시도별 분할)
      search_index.json (검색 + 내 주변 찾기용, 루트) — 이름/지역/좌표 포함

2026-09-04 실제 API 응답으로 필드명 확정(fetch_wifi.py --probe 결과):
INSTL_PLC_NM(장소명)/LCTN_ROAD_NM_ADDR(도로명주소)/INSTL_CTPV_NM(시도)/INSTL_SGG_NM(시군구)/
SRVC_PROV_NM(제공사)/WIFI_SSID(SSID)/WGS84_LAT/WGS84_LOT(경도, LNG 아님 주의)/DAT_CRTR_YMD(기준일)

사용법:
  python scripts/process_data.py [--limit N]
"""
import json, re, sys, argparse
from pathlib import Path
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent.parent
RAW = ROOT / "_rawdata" / "wifi_raw.json"
RAWDATA_DIR = ROOT / "_rawdata"
SEARCH_INDEX_OUT = ROOT / "search_index.json"

FIELD_MAP = {
    "placeName": ["INSTL_PLC_NM"],
    "placeDetail": ["INSTL_PLC_DTL"],
    "addr": ["LCTN_ROAD_NM_ADDR", "LCTN_LOTNO_ADDR"],
    "sido": ["INSTL_CTPV_NM"],
    "sigungu": ["INSTL_SGG_NM"],
    "provider": ["SRVC_PROV_NM"],
    "facilityType": ["INSTL_FCLT_SE_NM"],
    "ssid": ["WIFI_SSID"],
    "lat": ["WGS84_LAT"],
    "lng": ["WGS84_LOT"],
    "refDate": ["DAT_CRTR_YMD"],
}


def pick(d: dict, keys):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return str(d[k]).strip()
    return ""


def pick_float(d: dict, keys):
    v = pick(d, keys)
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# 동/읍/면 추출 (wooapay와 동일 패턴) — 주소에서 "시/군/구" 다음 토큰 또는 괄호 안 법정동 표기
_DONG_RE1 = re.compile(r"(?:시|군|구)\s+([가-힣0-9]+동(?:\d+가)?|[가-힣0-9]+(?:읍|면))(?:\s|\(|$)")
_DONG_RE2 = re.compile(r"\(([가-힣0-9]+동(?:\d+가)?)[,)]")


def extract_dong(addr: str):
    if not addr:
        return None
    m = _DONG_RE1.search(addr)
    if m:
        return m.group(1)
    m2 = _DONG_RE2.search(addr)
    if m2:
        return m2.group(1)
    return None


DO_MAP = {
    "서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구",
    "인천광역시": "인천", "광주광역시": "광주", "대전광역시": "대전",
    "울산광역시": "울산", "세종특별자치시": "세종", "경기도": "경기",
    "강원특별자치도": "강원", "강원도": "강원",
    "충청북도": "충북", "충청남도": "충남",
    "전북특별자치도": "전북", "전라북도": "전북", "전라남도": "전남",
    "경상북도": "경북", "경상남도": "경남", "제주특별자치도": "제주", "제주도": "제주",
}


def guess_sido(raw: str, sggu: str):
    text = (raw or "").strip()
    sggu = (sggu or "").strip()
    # 전남+광주 통합특별시 — 시군구가 "구"로 끝나면 광주, 아니면 전남 (wooapay에서 확립된 판별 규칙)
    if text == "전남광주통합특별시":
        return "광주" if sggu.endswith("구") else "전남"
    if text in DO_MAP:
        return DO_MAP[text]
    # 이미 축약형("서울", "경기" 등)으로 오는 경우 그대로 사용
    if text in DO_MAP.values():
        return text
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="로컬 미리보기용: 앞에서 N개만 처리")
    args = ap.parse_args()

    if not RAW.exists():
        raise SystemExit(f"{RAW} 없음 — 먼저 scripts/fetch_wifi.py를 실행하세요.")

    raw = json.loads(RAW.read_text(encoding="utf-8"))
    if args.limit:
        raw = raw[:args.limit]
        print(f"[--limit] 상위 {len(raw)}개만 처리 (로컬 미리보기 모드)")

    items = []
    skipped = 0
    for d in raw:
        place_name = pick(d, FIELD_MAP["placeName"])
        addr = pick(d, FIELD_MAP["addr"])
        if not place_name or not addr:
            skipped += 1
            continue

        do_raw = pick(d, FIELD_MAP["sido"])
        sigungu = pick(d, FIELD_MAP["sigungu"])
        do_short = guess_sido(do_raw, sigungu)
        if not do_short or not sigungu:
            skipped += 1
            continue

        dong = extract_dong(addr) or "기타"
        lat = pick_float(d, FIELD_MAP["lat"])
        lng = pick_float(d, FIELD_MAP["lng"])
        place_detail = pick(d, FIELD_MAP["placeDetail"])

        items.append({
            "placeName": place_name,
            "doShort": do_short,
            "sigungu": sigungu,
            "dong": dong,
            "addr": addr,
            "placeDetail": place_detail,
            "facilityType": pick(d, FIELD_MAP["facilityType"]),
            "provider": pick(d, FIELD_MAP["provider"]),
            "ssid": pick(d, FIELD_MAP["ssid"]),
            "lat": lat,
            "lng": lng,
            "refDate": pick(d, FIELD_MAP["refDate"]),
        })

    by_do = defaultdict(list)
    for i in items:
        by_do[i["doShort"]].append(i)

    RAWDATA_DIR.mkdir(parents=True, exist_ok=True)
    for do, group in by_do.items():
        out = RAWDATA_DIR / f"wifi_{do}.json"
        out.write_text(json.dumps(group, ensure_ascii=False), encoding="utf-8")
        size_mb = out.stat().st_size / 1024 / 1024
        print(f"  {do}: {len(group)}개 → {out.name} ({size_mb:.1f}MB)")

    print(f"\n총 {len(items)}개 저장 (시도 {len(by_do)}개 파일로 분할, 제외: {skipped}건)")

    do_counts = Counter(i["doShort"] for i in items)
    print("\n지역별 수:")
    for do, cnt in sorted(do_counts.items(), key=lambda x: -x[1]):
        print(f"  {do}: {cnt}개")

    dong_counts = Counter((i["doShort"], i["sigungu"], i["dong"]) for i in items)
    no_dong = sum(1 for i in items if i["dong"] == "기타")
    if items:
        print(f"\n동/읍/면 조합 수: {len(dong_counts)}개 (동 추출 실패 → '기타' 처리: {no_dong}개, {no_dong/len(items)*100:.1f}%)")

    has_coord = sum(1 for i in items if i["lat"] and i["lng"])
    print(f"좌표 있는 항목: {has_coord}개 ({has_coord/len(items)*100:.1f}%)" if items else "")

    # 검색 인덱스 (짧은 키로 용량 최소화) — 좌표 포함(내 주변 찾기용)
    index = [
        {"n": i["placeName"], "do": i["doShort"], "sg": i["sigungu"], "dg": i["dong"],
         "lat": i["lat"], "lng": i["lng"]}
        for i in items
    ]
    SEARCH_INDEX_OUT.write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    size_mb = SEARCH_INDEX_OUT.stat().st_size / 1024 / 1024
    print(f"\n검색 인덱스 {len(index)}건 저장 → {SEARCH_INDEX_OUT} ({size_mb:.1f}MB)")


if __name__ == "__main__":
    main()
