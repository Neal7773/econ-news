# 깃허브 서버에서 각 뉴스 출처가 열리는지 확인하는 1회용 시험 프로그램
import re, datetime, urllib.request
from bs4 import BeautifulSoup

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
SOURCES = {
    "네이버 증권 속보": "https://news.naver.com/breakingnews/section/101/258",
    "네이버 금융 실시간속보": "https://finance.naver.com/news/news_list.naver?mode=LSS2D&section_id=101&section_id2=258",
    "한국경제 증권 RSS": "https://www.hankyung.com/feed/finance",
    "매일경제 증권 RSS": "https://www.mk.co.kr/rss/50200011/",
    "연합뉴스 경제 RSS": "https://www.yna.co.kr/rss/economy.xml",
    "DART 오늘공시 RSS": "https://dart.fss.or.kr/api/todayRSS.xml",
}

def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read()
        cs = r.headers.get_content_charset() or ("euc-kr" if "finance.naver" in url else "utf-8")
        return r.status, raw.decode(cs, errors="replace")

out = [f"시험 시각(UTC): {datetime.datetime.utcnow():%Y-%m-%d %H:%M}", ""]
for name, url in SOURCES.items():
    try:
        status, html = fetch(url)
        soup = BeautifulSoup(html, "html.parser")
        items = []
        if "news.naver.com" in url:
            for a in soup.select("a.sa_text_title"):
                t = a.get_text(" ", strip=True)
                if t: items.append((t, a.get("href")))
        elif "finance.naver" in url:
            for a in soup.select("dd.articleSubject a, dt.articleSubject a"):
                t = a.get_text(" ", strip=True)
                if t: items.append((t, "https://finance.naver.com" + a.get("href", "")))
        else:
            for it in soup.find_all("item"):
                t = it.find("title"); items.append((t.get_text(strip=True) if t else "", ""))
        out.append(f"[{name}] 성공 (HTTP {status}) - 기사 {len(items)}개 읽힘")
        for t, h in items[:5]:
            out.append(f"   - {t}  {h or ''}")
    except Exception as e:
        out.append(f"[{name}] 실패 - {type(e).__name__}: {e}")
    out.append("")

open("test/result.txt", "w", encoding="utf-8").write("\n".join(out))
print("\n".join(out))
