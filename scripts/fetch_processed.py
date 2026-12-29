#!/usr/bin/env python3
"""fetch_processed.py - 식약처 식품영양성분DB(15127578) 전체 → _rawdata/processed_raw.jsonl.gz (커밋하지 않는 중간 파일)

가공식품·원재료성 식품을 필요한 항목만 담는다. 선별은 select_processed.py 가 한다.
사용: python scripts/fetch_processed.py   (환경변수 DATA_GO_KR_API_KEY)
"""
import os, sys, json, gzip, time, urllib.parse, urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "_rawdata" / "processed_raw.jsonl.gz"
URL = "https://apis.data.go.kr/1471000/FoodNtrCpntDbInfo03/getFoodNtrCpntDbInq03"
KEY = os.environ.get("DATA_GO_KR_API_KEY") or sys.exit("환경변수 DATA_GO_KR_API_KEY 가 필요합니다.")

# 저장 이름 → API 항목
FIELDS = dict(code="FOOD_CD", name="FOOD_NM_KR", group="DB_GRP_NM", cat="FOOD_CAT1_NM", cat2="FOOD_CAT2_NM",
              maker="MAKER_NM", imp="IMP_YN", base="SERVING_SIZE", weight="Z10500", report="ITEM_REPORT_NO", updated="UPDATE_DATE",
              energy="AMT_NUM1", water="AMT_NUM2", protein="AMT_NUM3", fat="AMT_NUM4", carb="AMT_NUM6", sugar="AMT_NUM7",
              fiber="AMT_NUM8", calcium="AMT_NUM9", iron="AMT_NUM10", potassium="AMT_NUM12", sodium="AMT_NUM13",
              chole="AMT_NUM23", satfat="AMT_NUM24", transfat="AMT_NUM25")


def page(p):
    q = urllib.parse.urlencode(dict(serviceKey=KEY, type="json", pageNo=p, numOfRows=100))
    last = ""
    for i in range(8):
        try:
            body = json.loads(urllib.request.urlopen(URL + "?" + q, timeout=90).read().decode("utf-8", "replace"))["body"]
            return int(body["totalCount"]), [{k: (it.get(v) or "").strip() for k, v in FIELDS.items()} for it in body["items"]]
        except Exception as e:
            last = type(e).__name__
            time.sleep(3 * (i + 1))
    raise RuntimeError("page %d 실패 (%s)" % (p, last))


def main():
    t0 = time.time()
    total, rows = page(1)
    last = (total + 99) // 100
    OUT.parent.mkdir(exist_ok=True)
    seen = 0
    with gzip.open(OUT, "wt", encoding="utf-8", compresslevel=6) as f, ThreadPoolExecutor(4) as ex:
        def dump(rs):
            nonlocal seen
            for r in rs:
                if r["group"] != "음식":          # 음식은 기존 표준데이터로 이미 있음
                    f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
            seen += len(rs)
        dump(rows)
        for i, (_, rs) in enumerate(ex.map(page, range(2, last + 1)), 2):
            dump(rs)
            if i % 200 == 0:
                print("page %d/%d, %ds" % (i, last, time.time() - t0), flush=True)
    if seen < total * 0.98:
        raise SystemExit("부족 %d/%d" % (seen, total))
    print("받음 %d / 전체 %d, %.1fMB, %ds" % (seen, total, OUT.stat().st_size / 1e6, time.time() - t0))


if __name__ == "__main__":
    main()
