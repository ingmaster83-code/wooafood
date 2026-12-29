#!/usr/bin/env python3
"""select_processed.py - processed_raw.jsonl.gz(33만 건)에서 페이지로 만들 제품 약 4만 건을 고른다.

선별: 주요 영양성분이 온전하고 제조사가 있는 제품. 널리 알려진 회사 제품을 먼저 담고,
나머지는 같은 품목(식품코드 앞부분)별로 돌아가며 최신 품목보고 순으로 채운다.
같은 품목 비교값(중앙값·순위)은 선별 전 전체 자료로 계산한다.
출력: _rawdata/processed.json.xz (커밋 대상)
"""
import gzip, json, lzma, re, sys, hashlib, bisect, collections
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "_rawdata" / "processed_raw.jsonl.gz"
OUT = ROOT / "_rawdata" / "processed.json.xz"
TARGET = 40000

NUTS = ("energy", "protein", "fat", "carb", "sugar", "sodium", "satfat", "transfat", "chole", "fiber", "calcium", "iron", "potassium")
REQUIRED = ("energy", "protein", "fat", "carb", "sugar", "sodium")
COMPARE = ("energy", "protein", "fat", "carb", "sugar", "sodium", "satfat")

# (회사명 앞부분, 표시 이름) - 법인 표기를 지운 뒤 앞부분이 일치하면 같은 회사로 본다
MAJOR = [
    ("씨제이제일제당", "CJ제일제당"), ("CJ제일제당", "CJ제일제당"), ("오뚜기", "오뚜기"), ("농심", "농심"), ("삼양식품", "삼양식품"),
    ("롯데웰푸드", "롯데웰푸드"), ("롯데제과", "롯데웰푸드"), ("롯데푸드", "롯데웰푸드"), ("롯데칠성", "롯데칠성음료"), ("오리온", "오리온"),
    ("해태제과", "해태제과"), ("크라운", "크라운제과"), ("동원F&B", "동원F&B"), ("동원에프앤비", "동원F&B"), ("동원홈푸드", "동원홈푸드"),
    ("풀무원", "풀무원"), ("대상주식회사", "대상"), ("대상(", "대상"), ("대상 ", "대상"), ("빙그레", "빙그레"), ("매일유업", "매일유업"), ("남양유업", "남양유업"),
    ("서울우유", "서울우유"), ("팔도", "팔도"), ("샘표", "샘표"), ("하림", "하림"), ("에스피씨삼립", "SPC삼립"), ("삼립", "SPC삼립"), ("샤니", "샤니"),
    ("코카콜라", "코카콜라음료"), ("코카-콜라", "코카콜라음료"), ("동서식품", "동서식품"), ("광동제약", "광동제약"), ("웅진식품", "웅진식품"),
    ("정식품", "정식품"), ("사조대림", "사조대림"), ("사조오양", "사조오양"), ("농협목우촌", "농협목우촌"), ("비알코리아", "비알코리아"),
    ("파리크라상", "파리크라상"), ("씨제이푸드빌", "CJ푸드빌"), ("일동후디스", "일동후디스"), ("한국야쿠르트", "hy(한국야쿠르트)"),
    ("동아오츠카", "동아오츠카"), ("해태에이치티비", "해태에이치티비"), ("아워홈", "아워홈"), ("현대그린푸드", "현대그린푸드"),
    ("신세계푸드", "신세계푸드"), ("비지에프푸드", "BGF푸드"), ("면사랑", "면사랑"), ("오케이에프", "OKF"), ("청우식품", "청우식품"),
]
B2B = re.compile(r"완제품|증식용|반제품|업소용|OEM|시험용|수출용", re.I)


def company(maker):
    s = re.sub(r"\(주\)|㈜|주식회사|농업회사법인|유한회사|\(유\)|\(재\)|\(사\)", " ", maker)
    s = re.sub(r"\s+", " ", s).strip(" ,/·")
    raw = maker.replace("주식회사", "").replace("(주)", "").replace("㈜", "").strip()
    for prefix, label in MAJOR:
        if s.startswith(prefix) or raw.startswith(prefix):
            return label, True
    t = s.split(" ")
    if len(t) > 1 and any(("공장" in x or "지점" in x or "센터" in x) for x in t[1:]):
        s = t[0]
    s = re.sub(r"\s*(제?\d+\s*)?공장$", "", s).strip()
    return s or maker.strip(), False


def num(v):
    try:
        x = float(str(v).replace(",", ""))
    except ValueError:
        return None
    return x if 0 <= x < 100000 else None


def weight_of(text, unit):
    m = re.match(r"^\s*([\d,.]+)\s*(g|mL|ml|kg|L)\s*$", text or "")
    if not m:
        return None
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    u = m.group(2)
    if u in ("kg", "L"):
        v, u = v * 1000, "g" if u == "kg" else "mL"
    u = "mL" if u == "ml" else u
    return round(v, 1) if u == unit and 5 <= v <= 5000 else None


def clean_name(n):
    n = re.sub(r"\s+", " ", n).strip()
    return n.lstrip("!*#·,.-_+~ ").strip()


def key_name(n):
    return re.sub(r"[\s\-_·,.()\[\]]", "", n).lower()


def main():
    best = {}
    total = 0
    with gzip.open(SRC, "rt", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            total += 1
            if r["group"] != "가공식품" or not r["maker"] or r["maker"] == "해당없음" or not r["cat"]:
                continue
            base = re.match(r"^100\s*(g|mL|ml)$", r["base"])
            if not base:
                continue
            unit = "mL" if base.group(1).lower() == "ml" else "g"
            nut = {k: num(r[k]) for k in NUTS}
            if any(nut[k] is None for k in REQUIRED):
                continue
            if nut["energy"] > 950 or nut["protein"] + nut["fat"] + nut["carb"] > 106 or nut["sugar"] > nut["carb"] + 1.5:
                continue
            if nut["satfat"] is not None and nut["satfat"] > nut["fat"] + 0.6:
                continue
            name = clean_name(r["name"])
            if len(name) < 2 or B2B.search(name):
                continue
            comp, major = company(r["maker"])
            p = r["code"].split("-")
            gkey = p[0] + "-" + (p[1][:3] if len(p) > 1 else "")
            item = dict(code=r["code"], name=name, maker=r["maker"], brand=comp, major=major, cat=r["cat"], g=gkey, unit=unit,
                        weight=weight_of(r["weight"], unit), report=r["report"], updated=r["updated"], imp=r["imp"], nut=nut)
            k = (key_name(name), comp)
            old = best.get(k)
            if old is None or (item["weight"] is not None, item["report"]) > (old["weight"] is not None, old["report"]):
                best[k] = item
    pool = list(best.values())
    print("전체", total, "조건 통과(중복 제거)", len(pool), "주요 회사", sum(1 for x in pool if x["major"]))

    # 같은 품목 비교값
    groups = collections.defaultdict(list)
    for x in pool:
        groups[x["g"]].append(x)
    stats, sorted_vals = {}, {}
    for g, lst in groups.items():
        sv = {k: sorted(x["nut"][k] for x in lst if x["nut"][k] is not None) for k in COMPARE}
        sorted_vals[g] = sv
        stats[g] = {"n": len(lst), "med": {k: (v[len(v) // 2] if v else None) for k, v in sv.items()}}

    picked = [x for x in pool if x["major"]]
    if len(picked) > TARGET * 3 // 4:
        picked.sort(key=lambda x: (x["weight"] is not None, x["report"]), reverse=True)
        picked = picked[:TARGET * 3 // 4]
    rest = collections.defaultdict(list)
    for x in pool:
        if not x["major"] and x["imp"] == "N" and x["weight"] is not None:
            rest[x["g"]].append(x)
    queues = [sorted(v, key=lambda x: x["report"]) for _, v in sorted(rest.items())]  # pop() = 최신
    while len(picked) < TARGET and queues:
        for q in queues:
            if q and len(picked) < TARGET:
                picked.append(q.pop())
        queues = [q for q in queues if q]

    for x in picked:
        x["slug"] = (re.sub(r"[^0-9A-Za-z가-힣]+", "-", x["name"]).strip("-")[:40].strip("-") or "food") + "-" + hashlib.md5(x["code"].encode()).hexdigest()[:6]
        x["below"] = {k: bisect.bisect_left(sorted_vals[x["g"]][k], x["nut"][k]) for k in COMPARE if x["nut"][k] is not None}
        del x["major"]
    assert len({x["slug"] for x in picked}) == len(picked), "slug 중복"
    used = {x["g"] for x in picked}
    with lzma.open(OUT, "wt", encoding="utf-8", preset=9) as f:
        json.dump({"groups": {g: stats[g] for g in used}, "items": picked}, f, ensure_ascii=False, separators=(",", ":"))
    print("선별", len(picked), "품목군", len(used), "파일", round(OUT.stat().st_size / 1e6, 2), "MB")
    print(collections.Counter(x["brand"] for x in picked).most_common(25))
    print(collections.Counter(x["cat"] for x in picked).most_common(40))


if __name__ == "__main__":
    main()
