#!/usr/bin/env python3
"""build_processed_site.py - 가공식품 영양성분 페이지 생성 → wooafood/product/ (Jekyll 이 정적 파일로 복사), 사이트맵.

입력: _rawdata/processed.json.xz (select_processed.py)
사용: python scripts/build_processed_site.py   (배포 워크플로가 Jekyll 빌드 전에 실행)
"""
import json, lzma, re, sys, html, shutil, time, collections, urllib.parse
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "product"
BASE = "https://wooafood.wooahouse.com"
PER_LIST = 200
WRITTEN = []

# 식약처 1일 영양성분 기준치 (2,000kcal 기준)
DV = dict(energy=2000, carb=324, sugar=100, protein=55, fat=54, satfat=15, chole=300, sodium=2000, fiber=25, calcium=700, iron=12, potassium=3500)
LABEL = dict(energy=("열량", "kcal"), carb=("탄수화물", "g"), sugar=("당류", "g"), protein=("단백질", "g"), fat=("지방", "g"),
             satfat=("포화지방", "g"), transfat=("트랜스지방", "g"), chole=("콜레스테롤", "mg"), sodium=("나트륨", "mg"), fiber=("식이섬유", "g"),
             calcium=("칼슘", "mg"), iron=("철", "mg"), potassium=("칼륨", "mg"))
ORDER = ("energy", "carb", "sugar", "protein", "fat", "satfat", "transfat", "chole", "sodium", "fiber", "calcium", "iron", "potassium")
AD = ('<div class="ad-slot"><ins class="adsbygoogle" style="display:block" data-ad-client="ca-pub-6464921081676309" '
      'data-ad-slot="7080296704" data-ad-format="auto" data-full-width-responsive="true"></ins>'
      '<script>(adsbygoogle = window.adsbygoogle || []).push({});</script></div>')


def esc(s):
    return html.escape(str(s), quote=True)


def q(path):
    return urllib.parse.quote(path)


def slugify(s, n=50):
    return re.sub(r"[^0-9A-Za-z가-힣]+", "-", s).strip("-")[:n].strip("-") or "etc"


def fmt(v):
    if v is None:
        return "-"
    if v >= 100:
        return format(int(v + 0.5), ",")
    s = "%.1f" % v if v >= 1 or v == 0 else "%.2f" % v
    return s.rstrip("0").rstrip(".") if "." in s else s


def josa(word, a="은", b="는"):
    c = word.rstrip(")] ")[-1:]
    if "가" <= c <= "힣":
        return a if (ord(c) - 0xAC00) % 28 else b
    return "%s(%s)" % (a, b)


def amount(v, unit):
    return "%s%s" % (format(int(v) if v == int(v) else v, ","), unit)


def table(head, rows):
    return '<div class="nt-wrap"><table class="nt"><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
        "".join("<th>%s</th>" % h for h in head), "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in r) for r in rows))


def chips(items):
    return '<div class="hub-chips">%s</div>' % "".join('<a class="hub-chip" href="%s">%s</a>' % (u, esc(n)) for n, u in items)


def section(title, body):
    return '<div class="camp-section"><h2>%s</h2>%s</div>' % (title, body)


def crumbs(trail):
    parts = ['<a href="%s">%s</a>' % (u, esc(n)) for n, u in trail[:-1]] + ["<span>%s</span>" % esc(trail[-1][0])]
    return '<nav class="breadcrumb" aria-label="위치">%s</nav>' % "<span>›</span>".join(parts)


def layout(path, title, desc, body, trail, related):
    url = BASE + q(path)
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": BASE + q(u)} for i, (n, u) in enumerate(trail)]}
    return """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>%(title)s | 우아칼로리</title>
<meta name="description" content="%(desc)s">
<link rel="canonical" href="%(url)s">
<meta property="og:type" content="article">
<meta property="og:title" content="%(title)s | 우아칼로리">
<meta property="og:description" content="%(desc)s">
<meta property="og:url" content="%(url)s">
<meta property="og:image" content="%(base)s/assets/og-image.png">
<meta property="og:site_name" content="우아칼로리">
<link rel="stylesheet" href="/assets/css/main.css">
<script async src="https://www.googletagmanager.com/gtag/js?id=G-9ZGENFSXWC"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','G-9ZGENFSXWC');</script>
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-6464921081676309" crossorigin="anonymous"></script>
<script type="application/ld+json">%(ld)s</script>
</head>
<body>
<header class="site-header"><div class="header-inner">
<a href="/" class="site-logo"><span class="logo-icon">🍚</span><span class="logo-text">우아칼로리</span></a>
<nav class="header-nav"><a href="/product/">가공식품</a><a href="/category/">분류별</a><a href="/search/">검색</a><a href="https://wooahouse.com">WooaHouse →</a></nav>
</div></header>
<script src="/assets/js/wooa-sites-bar.js"></script>
<main class="site-main">
<div class="page-with-sidebar">
<div class="camp-page">
%(crumbs)s
%(body)s
</div>
<aside class="tool-sidebar"></aside>
</div>
</main>
<script src="/assets/js/wooa-sidebar.js"></script>
%(related)s
<footer class="site-footer"><div class="footer-inner">
<p class="footer-disclaimer">본 정보는 식품의약품안전처 식품영양성분 데이터베이스를 기반으로 합니다.<br>실제 제품 표시와 차이가 있을 수 있으니 참고용으로 확인하세요.</p>
<p class="footer-links"><a href="https://wooahouse.com">WooaHouse</a> · <a href="https://wooalife.wooahouse.com">우아생활</a> · <a href="/privacy/">개인정보처리방침</a></p>
<p class="copyright">&copy; 2026 우아칼로리 · WooaHouse. All rights reserved.</p>
</div></footer>
</body>
</html>
""" % dict(title=esc(title), desc=esc(desc[:155]), url=url, base=BASE, ld=json.dumps(ld, ensure_ascii=False).replace("</", "<\\/"),
           crumbs=crumbs(trail), body=body, related=related)


def write(path, text):
    f = ROOT / path.strip("/") / "index.html"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")
    WRITTEN.append(path)


def pager(base, n, total):
    if total <= 1:
        return ""
    nums = sorted({1, total, *range(max(1, n - 4), min(total, n + 4) + 1)})
    return section("다른 쪽", chips([("[%d]" % i if i == n else str(i), base if i == 1 else "%s%d/" % (base, i)) for i in nums]))


def url_of(x):
    return "/product/%s/" % x["slug"]


def item_rows(lst, extra=("energy", "sugar", "protein", "sodium")):
    return table(["제품 (100g·mL당)", "회사"] + ["%s(%s)" % LABEL[k] for k in extra],
                 [['<a href="%s">%s</a>' % (url_of(x), esc(x["name"])), esc(x["brand"])] + [fmt(x["nut"][k]) for k in extra] for x in lst])


def main():
    t0 = time.time()
    with lzma.open(ROOT / "_rawdata" / "processed.json.xz", "rt", encoding="utf-8") as f:
        data = json.load(f)
    items, groups = data["items"], data["groups"]
    related = (ROOT / "_includes" / "wooa_related.html").read_text(encoding="utf-8")
    if OUT.exists():
        shutil.rmtree(OUT)
    for f in ROOT.glob("sitemap-product-*.xml"):
        f.unlink()
    OUT.mkdir()
    items.sort(key=lambda x: (x["name"], x["slug"]))

    by_cat, by_brand, by_group = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
    for x in items:
        by_cat[x["cat"]].append(x)
        by_brand[x["brand"]].append(x)
        by_group[x["g"]].append(x)
    cat_slug = {c: slugify(c) for c in by_cat}
    brand_slug = {b: slugify(b) for b, lst in by_brand.items() if len(lst) >= 10}
    assert len(set(brand_slug.values())) >= len(brand_slug) - 20
    seen = collections.Counter()
    for b in sorted(brand_slug):                     # 같은 주소가 되는 회사명은 번호를 붙인다
        s = brand_slug[b]
        seen[s] += 1
        if seen[s] > 1:
            brand_slug[b] = "%s-%d" % (s, seen[s])
    pos = {}
    for lst in by_brand.values():
        for i, x in enumerate(lst):
            pos[x["slug"]] = i
    sorted_group = {(g, k): sorted(lst, key=lambda x: (x["nut"][k], x["slug"])) for g, lst in by_group.items() for k in ("sugar", "energy")}
    rank_at = {key: {x["slug"]: i for i, x in enumerate(lst)} for key, lst in sorted_group.items()}
    rank_cats = [c for c, lst in by_cat.items() if len(lst) >= 100]
    titles = collections.Counter((x["name"], x["brand"]) for x in items)

    for x in items:
        nut, unit, w = x["nut"], x["unit"], x["weight"]
        name, brand, cat = x["name"], x["brand"], x["cat"]
        per = "100" + unit
        total = {k: (v * w / 100 if v is not None else None) for k, v in nut.items()} if w else None
        boxes = '<div class="trust-box nt-boxes"><div><p>%s 기준</p><b>%s</b> kcal</div>' % (per, fmt(nut["energy"]))
        if w:
            boxes += '<div><p>총 내용량 %s 기준</p><b>%s</b> kcal</div>' % (amount(w, unit), fmt(total["energy"]))
        boxes += "</div>"

        lead = "<b>%s</b>%s %s의 %s 제품입니다. %s당 열량은 %skcal이고 " % (esc(name), josa(name), esc(brand), esc(cat), per, fmt(nut["energy"]))
        lead += "당류 %sg, 단백질 %sg, 지방 %sg, 나트륨 %smg이 들어 있습니다." % (fmt(nut["sugar"]), fmt(nut["protein"]), fmt(nut["fat"]), fmt(nut["sodium"]))
        if w:
            lead += " 총 내용량 %s%s 모두 먹으면 %skcal로, 하루 기준 2,000kcal의 %d%%입니다." % (
                amount(w, unit), "을" if unit == "g" else "를", fmt(total["energy"]), round(total["energy"] / 20))
            heavy = ["%s %d%%" % (LABEL[k][0], round(total[k] / DV[k] * 100)) for k in ("sodium", "sugar", "satfat")
                     if total.get(k) is not None and total[k] / DV[k] >= 0.4]
            if heavy:
                lead += " 한 번에 다 먹으면 1일 기준치 대비 %s에 이르니 나눠 먹는 것도 방법입니다." % ", ".join(heavy)

        base_for_dv = total or nut
        rows = []
        for k in ORDER:
            if nut.get(k) is None:
                continue
            label, u = LABEL[k]
            row = [label, fmt(nut[k]) + u]
            if w:
                row.append(fmt(total[k]) + u)
            row.append("%d%%" % round(base_for_dv[k] / DV[k] * 100) if k in DV else "-")
            rows.append(row)
        head = ["영양성분", "%s당" % per] + (["총 내용량(%s)" % amount(w, unit)] if w else []) + ["1일 기준치 대비(%s)" % ("총 내용량" if w else per)]
        body = '<div class="camp-header"><div class="camp-tags"><span class="tag tag-type">%s</span>%s</div>' % (
            esc(cat), '<span class="tag tag-env">수입</span>' if x["imp"] == "Y" else "")
        body += '<h1 class="camp-title">%s 칼로리·영양성분</h1><div class="camp-info-row"><span class="camp-info-icon">🏢</span><span>%s</span></div></div>' % (
            esc(name), esc(x["maker"]))
        body += boxes + '<p class="hub-lead">%s</p>' % lead + AD + section("📊 영양성분표", table(head, rows) +
                '<p class="nt-note">1일 영양성분 기준치는 2,000kcal 기준이며 개인의 필요량에 따라 다를 수 있습니다.</p>')

        g = groups[x["g"]]
        n = g["n"]
        if n >= 10:
            comp = []
            for k in ("energy", "sugar", "protein", "fat", "sodium"):
                med, below = g["med"][k], x["below"].get(k)
                if med is None or below is None:
                    continue
                r = below / n
                word = "적은 편" if r < 0.3 else "많은 편" if r > 0.7 else "중간 수준"
                label, u = LABEL[k]
                comp.append([label, fmt(nut[k]) + u, fmt(med) + u, "이보다 적은 제품 %d%% · %s" % (round(r * 100), word)])
            body += section("⚖️ 같은 품목 %s개 제품과 비교 (%s당)" % (format(n, ","), per),
                            table(["영양성분", "이 제품", "품목 중앙값", "위치"], comp) +
                            '<p class="nt-note">식품코드가 같은 품목군의 가공식품 %s개를 비교한 값입니다.</p>' % format(n, ","))
        for k, title in (("sugar", "당류가 더 적은 같은 품목"), ("energy", "열량이 더 낮은 같은 품목")):
            lst = sorted_group[(x["g"], k)]
            i = rank_at[(x["g"], k)][x["slug"]]
            lower = [y for y in lst[max(0, i - 60):i] if y["nut"][k] < nut[k] and y["unit"] == unit][-5:]
            if lower:
                body += section("🔎 " + title, item_rows(lower[::-1]))

        same = by_brand[brand]
        i = pos[x["slug"]]
        near = [same[(i + d) % len(same)] for d in range(1, min(len(same), 9))]
        if near:
            body += section("🏭 %s 다른 제품" % esc(brand), chips([(y["name"], url_of(y)) for y in near]))
        links = [("%s 전체" % cat, "/product/category/%s/" % cat_slug[cat])]
        if cat in rank_cats:
            links.append(("%s 당류 적은 순" % cat, "/product/rank/%s-sugar/" % cat_slug[cat]))
            links.append(("%s 단백질 많은 순" % cat, "/product/rank/%s-protein/" % cat_slug[cat]))
        if brand in brand_slug:
            links.append(("%s 제품 목록" % brand, "/product/brand/%s/" % brand_slug[brand]))
        links.append(("가공식품 검색", "/product/"))
        body += chips(links) + AD
        body += '<div class="trust-box nt-src">식품의약품안전처 식품영양성분 데이터베이스%s 기준입니다. 제품은 리뉴얼·단종될 수 있으므로 정확한 값은 포장의 영양정보 표시를 확인하세요.</div>' % (
            (" (%s 갱신분)" % x["updated"]) if x["updated"] else "")

        title = "%s 칼로리·영양성분 %skcal (%s)" % (name, fmt(nut["energy"]), brand)
        if titles[(name, brand)] > 1:
            title += " %s" % x["slug"][-6:]
        desc = "%s %s의 영양성분. %s당 %skcal, 당류 %sg, 단백질 %sg, 나트륨 %smg%s" % (
            brand, name, per, fmt(nut["energy"]), fmt(nut["sugar"]), fmt(nut["protein"]), fmt(nut["sodium"]),
            (", 총 %s 기준 %skcal" % (amount(w, unit), fmt(total["energy"]))) if w else "")
        trail = [("홈", "/"), ("가공식품", "/product/"), (cat, "/product/category/%s/" % cat_slug[cat]), (name, url_of(x))]
        write(url_of(x), layout(url_of(x), title, desc, body, trail, related))

    def listing(base, lst, heading, sub, desc, trail):
        total = (len(lst) + PER_LIST - 1) // PER_LIST
        for n in range(1, total + 1):
            path = base if n == 1 else "%s%d/" % (base, n)
            part = lst[(n - 1) * PER_LIST: n * PER_LIST]
            tail = "" if n == 1 else " (%d쪽)" % n
            body = '<div class="hub-header"><h1>%s%s</h1><p>%s</p></div>' % (esc(heading), tail, esc(sub)) + AD + item_rows(part) + pager(base, n, total)
            write(path, layout(path, heading + tail, desc + tail, body, trail, related))

    for c, lst in by_cat.items():
        base = "/product/category/%s/" % cat_slug[c]
        listing(base, lst, "%s 칼로리·영양성분 %d개" % (c, len(lst)), "가나다순 · 100g(mL)당",
                "%s 가공식품 %d개의 열량, 당류, 단백질, 나트륨 비교." % (c, len(lst)), [("홈", "/"), ("가공식품", "/product/"), (c, base)])
    for b, slug in brand_slug.items():
        lst = by_brand[b]
        base = "/product/brand/%s/" % slug
        listing(base, lst, "%s 제품 칼로리·영양성분 %d개" % (b, len(lst)), "가나다순 · 100g(mL)당",
                "%s 가공식품 %d개의 열량, 당류, 단백질, 나트륨." % (b, len(lst)), [("홈", "/"), ("가공식품", "/product/"), (b, base)])

    ranks = (("sugar", "당류 적은", False), ("energy", "열량 낮은", False), ("protein", "단백질 많은", True), ("sodium", "나트륨 적은", False))
    for c in rank_cats:
        for k, label, rev in ranks:
            lst = sorted(by_cat[c], key=lambda x: (-x["nut"][k] if rev else x["nut"][k], x["nut"]["energy"], x["name"]))[:100]
            path = "/product/rank/%s-%s/" % (cat_slug[c], k)
            head = "%s %s 제품 100" % (c, label)
            body = '<div class="hub-header"><h1>%s</h1><p>%s %d개 제품 중 100g(mL)당 값 기준</p></div>' % (esc(head), esc(c), len(by_cat[c])) + AD
            body += item_rows(lst) + section("다른 순위", chips([("%s %s" % (c, l), "/product/rank/%s-%s/" % (cat_slug[c], kk)) for kk, l, _ in ranks if kk != k] +
                                                             [("%s 전체" % c, "/product/category/%s/" % cat_slug[c])]))
            write(path, layout(path, head, "%s 중에서 %s 제품 100개를 100g(mL)당 값으로 정리했습니다." % (c, label), body,
                               [("홈", "/"), ("가공식품", "/product/"), (head, path)], related))

    count = format(len(items), ",")
    cats = sorted(by_cat, key=lambda c: -len(by_cat[c]))
    brands = sorted(brand_slug, key=lambda b: -len(by_brand[b]))[:60]
    body = """<div class="hub-header"><h1>가공식품 칼로리·영양성분 %s개</h1><p>제품 이름으로 열량·당류·단백질·나트륨을 확인하세요</p></div>
<div class="search-wrap nt-search"><input id="pq" type="search" class="search-input" placeholder="예) 신라면, 바나나맛우유" autocomplete="off" aria-label="가공식품 검색"></div>
<div id="pr" class="nt-results"></div>
<p class="hub-lead">마트와 편의점에서 파는 가공식품의 영양성분을 제품 단위로 정리했습니다. 100g(mL)당 값과 함께 <b>총 내용량을 다 먹었을 때의 열량</b>, 1일 기준치 대비 비율, 같은 품목 제품과의 비교를 볼 수 있습니다.</p>
%s%s%s%s
<script>
(function(){var i=document.getElementById('pq'),o=document.getElementById('pr'),d=null,l=null;
function n(s){return s.toLowerCase().replace(/\\s+/g,'')}
function r(){var v=n(i.value);o.textContent='';if(v.length<2||!d)return;var c=0;for(var k=0;k<d.length&&c<30;k++){if(n(d[k][1]+d[k][0]).indexOf(v)>=0||n(d[k][0]).indexOf(v)>=0){var a=document.createElement('a');a.href='/product/'+d[k][2]+'/';a.textContent=d[k][0]+' · '+d[k][1]+' · '+d[k][3]+'kcal';o.appendChild(a);c++}}if(!c)o.textContent='검색 결과가 없습니다.'}
i.addEventListener('input',function(){if(!l)l=fetch('/product/search.json').then(function(x){return x.json()}).then(function(x){d=x;r()});r()})})();
</script>""" % (count, AD,
                section("📂 식품 유형별", chips([("%s (%d)" % (c, len(by_cat[c])), "/product/category/%s/" % cat_slug[c]) for c in cats])),
                section("📈 골라 보기", chips([("%s %s" % (c, l), "/product/rank/%s-%s/" % (cat_slug[c], k)) for c in cats[:8] if c in rank_cats for k, l, _ in ranks[:3]])),
                section("🏭 회사별", chips([("%s (%d)" % (b, len(by_brand[b])), "/product/brand/%s/" % brand_slug[b]) for b in brands])))
    write("/product/", layout("/product/", "가공식품 칼로리·영양성분 검색 %s개" % count,
                              "가공식품 %s개의 열량, 당류, 단백질, 나트륨을 제품명으로 검색하고 같은 품목과 비교하세요." % count, body,
                              [("홈", "/"), ("가공식품", "/product/")], related))
    (OUT / "search.json").write_text(json.dumps([[x["name"], x["brand"], x["slug"], fmt(x["nut"]["energy"])] for x in items],
                                                ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    today = time.strftime("%Y-%m-%d")
    for n in range(0, len(WRITTEN), 45000):
        urls = "".join("<url><loc>%s%s</loc><lastmod>%s</lastmod></url>" % (BASE, q(p), today) for p in WRITTEN[n:n + 45000])
        (ROOT / ("sitemap-product-%d.xml" % (n // 45000 + 1))).write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">%s</urlset>\n' % urls, encoding="utf-8")
    print("제품", len(items), "유형", len(by_cat), "회사", len(brand_slug), "총 페이지", len(WRITTEN), "elapsed", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
