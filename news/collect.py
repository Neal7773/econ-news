# 뉴스 수집기: 깃허브 서버에서 주기적으로 실행됩니다.
# 하는 일: 수집 -> 중복 제거 -> 꼬리표 -> data/news/날짜.jsonl 에 추가 -> data/daily/날짜.json 집계
import os, re, json, csv, time, hashlib, datetime as dt, urllib.request, email.utils
from bs4 import BeautifulSoup
import rules

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept-Language": "ko-KR,ko;q=0.9"}
LOG = []


def get(url, enc=None):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        raw = r.read()
        cs = enc or r.headers.get_content_charset() or "utf-8"
        return raw.decode(cs, errors="replace")


def clean(t):
    t = re.sub(r"<!\[CDATA\[|\]\]>", "", t or "")
    t = BeautifulSoup(t, "html.parser").get_text(" ", strip=True) if "<" in t else t
    return re.sub(r"\s+", " ", t).strip()


def rel_time(s):
    """'3분전', '2시간전' 같은 상대시간 -> KST 시각"""
    s = s or ""
    m = re.search(r"(\d+)\s*분", s)
    if m: return NOW - dt.timedelta(minutes=int(m.group(1)))
    m = re.search(r"(\d+)\s*시간", s)
    if m: return NOW - dt.timedelta(hours=int(m.group(1)))
    m = re.search(r"(\d{4})\.(\d{2})\.(\d{2})\.?\s*(오전|오후)?\s*(\d{1,2}):(\d{2})", s)
    if m:
        y, mo, d, ap, h, mi = m.groups(); h = int(h)
        if ap == "오후" and h < 12: h += 12
        if ap == "오전" and h == 12: h = 0
        return dt.datetime(int(y), int(mo), int(d), h, int(mi), tzinfo=KST)
    return None


def rss_time(s):
    try:
        return email.utils.parsedate_to_datetime(s).astimezone(KST)
    except Exception:
        try:
            return dt.datetime.fromisoformat(s).astimezone(KST)
        except Exception:
            return None


# ---------------- 출처별 수집 ----------------
def naver():
    items = []
    # 1) 날짜·페이지 지정 목록(옛 주소) 시도 - 여러 페이지를 볼 수 있어 빠짐이 적음
    dates = [NOW] + ([NOW - dt.timedelta(days=1)] if NOW.hour < 1 else [])
    pages = [(d, p) for d in dates for p in range(1, 6)]
    last_first = None
    for d, page in pages:
        url = f"https://news.naver.com/main/list.naver?mode=LS2D&mid=shm&sid1=101&sid2=258&date={d:%Y%m%d}&page={page}"
        try:
            soup = BeautifulSoup(get(url), "html.parser")
        except Exception as e:
            LOG.append(f"naver legacy p{page} 실패 {e}"); break
        got = 0
        lis = soup.select("ul.type06_headline li, ul.type06 li, li.sa_item")
        first = lis[0].select_one("a") if lis else None
        first = first.get("href") if first else None
        if page > 1 and first == last_first:
            continue  # 마지막 페이지를 넘어가면 같은 목록이 반복됨
        last_first = first
        for li in lis:
            a = None
            for cand in li.select("dt a, a.sa_text_title"):
                if cand.get_text(strip=True): a = cand; break
            if not a: continue
            press = li.select_one("span.writing, div.sa_text_press")
            when = li.select_one("span.date, div.sa_text_datetime")
            items.append({"title": clean(a.get_text(" ")), "link": a.get("href"), "press": press.get_text(strip=True) if press else "",
                          "pub": rel_time(when.get_text(" ", strip=True)) if when else None, "source": "네이버증권속보"})
            got += 1
        LOG.append(f"naver legacy {d:%m%d} p{page}: {got}")
    # (임시 진단) 섹션 페이지 원본 1회 저장
    dbg = os.path.join(DATA, "debug_naver.html")
    if not os.path.exists(dbg):
        try:
            open(dbg, "w", encoding="utf-8").write(get("https://news.naver.com/breakingnews/section/101/258"))
        except Exception as e:
            LOG.append(f"debug 저장 실패 {e}")
    # 2) 실패하면 최신 섹션 페이지
    if not items:
        soup = BeautifulSoup(get("https://news.naver.com/breakingnews/section/101/258"), "html.parser")
        for li in soup.select("li.sa_item"):
            a = li.select_one("a.sa_text_title")
            if not a: continue
            press = li.select_one("div.sa_text_press"); when = li.select_one("div.sa_text_datetime")
            items.append({"title": clean(a.get_text(" ")), "link": a.get("href"), "press": press.get_text(strip=True) if press else "",
                          "pub": rel_time(when.get_text(" ", strip=True)) if when else None, "source": "네이버증권속보"})
        LOG.append(f"naver section: {len(items)}")
    return items


def rss(url, source, press):
    soup = BeautifulSoup(get(url), "xml")
    out = []
    for it in soup.find_all("item"):
        t = it.find("title"); l = it.find("link"); p = it.find("pubDate") or it.find("date")
        link = l.get_text(strip=True) if l else ""
        out.append({"title": clean(t.get_text() if t else ""), "link": link, "press": press,
                    "pub": rss_time(p.get_text(strip=True)) if p else None, "source": source})
    LOG.append(f"{source}: {len(out)}")
    return out


SOURCES = [
    naver,
    lambda: rss("https://www.mk.co.kr/rss/50200011/", "매일경제증권", "매일경제"),
    lambda: rss("https://www.yna.co.kr/rss/economy.xml", "연합뉴스경제", "연합뉴스"),
    lambda: rss("https://www.yna.co.kr/rss/market.xml", "연합뉴스마켓", "연합뉴스"),
    lambda: rss("https://dart.fss.or.kr/api/todayRSS.xml", "DART", "DART"),
]


# ---------------- 꼬리표 ----------------
def load_stocks():
    path = os.path.join(DATA, "stocks.csv")
    names = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                n = row["name"].strip()
                if len(n) >= 2 and n not in rules.STOCK_BLACKLIST:
                    names.append((n, row["code"]))
    names.sort(key=lambda x: -len(x[0]))
    return names


STOCKS = load_stocks()


ALIAS = {"하이닉스": "SK하이닉스", "삼전": "삼성전자", "현대차": "현대차", "엘앤에프": "엘앤에프"}
PARTICLE = set("은는이가을를의도와과로에만,·")


def find_stocks(title):
    found, t = [], title
    for a, real in ALIAS.items():
        if a in t and real not in t:
            t = t.replace(a, real)
    for n, code in STOCKS:
        if n in t:
            if re.fullmatch(r"[가-힣]{2,3}", n):
                i = t.index(n); before = t[i - 1] if i else " "; after = t[i + len(n)] if i + len(n) < len(t) else " "
                if re.match(r"[가-힣]", before) or (re.match(r"[가-힣]", after) and after not in PARTICLE):
                    continue
            # 영문 이름은 단어 경계 확인
            if re.fullmatch(r"[A-Za-z0-9&\.\- ]+", n) and not re.search(rf"(?<![A-Za-z]){re.escape(n)}(?![A-Za-z])", t):
                continue
            found.append(n)
            t = t.replace(n, " " * len(n))
            if len(found) >= 5: break
    return found


def tag(item):
    t = item["title"]
    item["noise"] = any(w in t for w in rules.NOISE)
    if item["source"] == "DART":
        item["noise"] = not any(w in t.replace(" ", "") for w in [k.replace(" ", "") for k in rules.DART_KEEP])
        m = re.match(r"\((유가|코스닥|코넥스|기타)[^)]*\)\s*([^-]+?)\s*-", t)
        item["stocks"] = [m.group(2).strip()] if m else find_stocks(t)
        if m and m.group(1) in ("코넥스", "기타"): item["noise"] = True
    else:
        item["stocks"] = find_stocks(t)
    item["kinds"] = [k for k, w, words in rules.KINDS if any(x in t for x in words)]
    if item["source"] == "DART":
        if any(x in t for x in ["단일판매", "공급계약"]): item["kinds"].append("계약·수주")
    item["themes"] = [k for k, words in rules.THEMES.items() if any(x in t for x in words)]
    ts = item["pub"] or NOW
    hm = ts.hour * 100 + ts.minute
    trading = ts.weekday() < 5 and ts.strftime("%Y-%m-%d") not in rules.KRX_HOLIDAYS
    if not trading: item["session"] = "휴장일"
    elif 600 <= hm < 900: item["session"] = "장전"
    elif 900 <= hm < 1530: item["session"] = "정규장"
    elif 1530 <= hm < 2000: item["session"] = "애프터마켓"
    else: item["session"] = "야간"
    item["score"] = sum(w for k, w, _ in rules.KINDS if k in item["kinds"]) + (2 if item["stocks"] else 0)
    return item


def norm(t):
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)|<[^>]*>", " ", t)
    return re.sub(r"[^0-9A-Za-z가-힣]", "", t)


def grams(t):
    t = norm(t)
    return {t[i:i + 2] for i in range(len(t) - 1)}


# ---------------- 저장 ----------------
def main():
    os.makedirs(os.path.join(DATA, "news"), exist_ok=True)
    os.makedirs(os.path.join(DATA, "daily"), exist_ok=True)
    day = NOW.strftime("%Y-%m-%d")
    path = os.path.join(DATA, "news", f"{day}.jsonl")
    existing = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            existing = [json.loads(l) for l in f if l.strip()]
    # 어제 파일 마지막 부분도 중복 비교에 사용(자정 넘어갈 때)
    yday = (NOW - dt.timedelta(days=1)).strftime("%Y-%m-%d")
    ypath = os.path.join(DATA, "news", f"{yday}.jsonl")
    prev = []
    if os.path.exists(ypath):
        with open(ypath, encoding="utf-8") as f:
            prev = [json.loads(l) for l in f if l.strip()][-400:]
    seen_links = {x["link"] for x in existing + prev}
    seen_norm = {norm(x["title"]) for x in existing + prev}
    clusters = [(x["cluster"], grams(x["title"])) for x in (prev + existing) if x["source"] != "DART"][-1500:]

    new = []
    for fn in SOURCES:
        try:
            got = fn()
        except Exception as e:
            LOG.append(f"출처 실패 {getattr(fn, '__name__', 'rss')}: {type(e).__name__} {e}")
            continue
        for it in got:
            if not it["title"] or not it["link"]: continue
            if it["link"] in seen_links or norm(it["title"]) in seen_norm: continue
            # 오래된 기사(36시간 이전)는 무시
            if it["pub"] and (NOW - it["pub"]).total_seconds() > 36 * 3600: continue
            if it["pub"] and it["pub"] > NOW: it["pub"] = NOW  # 다음날 지면용 예약 기사 시각 보정
            seen_links.add(it["link"]); seen_norm.add(norm(it["title"]))
            tag(it)
            g = grams(it["title"])
            cid = None
            if it["source"] != "DART" and len(g) > 4:
                for c, cg in reversed(clusters):
                    if cg and len(g & cg) / len(g | cg) >= 0.42:
                        cid = c; break
            if not cid:
                cid = hashlib.md5((it["link"] + it["title"]).encode()).hexdigest()[:10]
            it["cluster"] = cid
            clusters.append((cid, g))
            it["id"] = hashlib.md5(it["link"].encode()).hexdigest()[:12]
            it["seen"] = NOW.strftime("%Y-%m-%d %H:%M")
            it["pub"] = it["pub"].strftime("%Y-%m-%d %H:%M") if it["pub"] else it["seen"]
            new.append(it)

    if new:
        with open(path, "a", encoding="utf-8") as f:
            for it in new:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
    all_today = existing + new

    # 일별 집계
    stock_n, theme_n, sessions, clus_press = {}, {}, {}, {}
    for x in all_today:
        if x.get("noise"): continue
        clus_press.setdefault(x["cluster"], set()).add(x["press"] or x["source"])
    counted = set()
    for x in all_today:
        if x.get("noise") or x["cluster"] in counted: continue
        counted.add(x["cluster"])
        for s in x["stocks"]: stock_n[s] = stock_n.get(s, 0) + 1
        for t in x["themes"]: theme_n[t] = theme_n.get(t, 0) + 1
        sessions[x["session"]] = sessions.get(x["session"], 0) + 1
    summary = {"date": day, "updated": NOW.strftime("%Y-%m-%d %H:%M"), "articles": len(all_today),
               "clusters": len(counted), "stock_mentions": dict(sorted(stock_n.items(), key=lambda k: -k[1])),
               "theme_mentions": dict(sorted(theme_n.items(), key=lambda k: -k[1])), "sessions": sessions,
               "multi_press": {c: len(p) for c, p in clus_press.items() if len(p) >= 3}}
    with open(os.path.join(DATA, "daily", f"{day}.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    with open(os.path.join(DATA, "last_run.txt"), "w", encoding="utf-8") as f:
        f.write(f"{NOW:%Y-%m-%d %H:%M} KST 신규 {len(new)}건 / 오늘 누적 {len(all_today)}건\n" + "\n".join(LOG) + "\n")
    print(f"신규 {len(new)}건, 오늘 누적 {len(all_today)}건"); print("\n".join(LOG))


if __name__ == "__main__":
    main()
