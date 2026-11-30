# 상장 종목 목록(종목명, 코드)을 data/stocks.csv 로 저장 - 주 1회 갱신
import os, csv, io, urllib.request
from bs4 import BeautifulSoup
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "stocks.csv")
UA = {"User-Agent": "Mozilla/5.0"}
import sys, datetime as dt, subprocess
STAMP = os.path.join(ROOT, "data", "stocks_updated.txt")
if os.path.exists(OUT) and os.path.exists(STAMP):
    last = dt.date.fromisoformat(open(STAMP).read().strip()[:10])
    if (dt.date.today() - last).days < 7:
        print("종목 목록 최신 - 생략"); sys.exit(0)
rows = []
try:  # 1) 한국거래소 KIND 상장법인 목록
    req = urllib.request.Request("https://kind.krx.co.kr/corpgeneral/corpList.do?method=download&searchType=13", headers=UA)
    html = urllib.request.urlopen(req, timeout=40).read().decode("euc-kr", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    for tr in soup.select("tr")[1:]:
        td = [x.get_text(strip=True) for x in tr.select("td")]
        if len(td) >= 3 and td[2].isalnum():
            rows.append({"name": td[0], "code": td[2].zfill(6), "market": td[1]})
    print("KIND:", len(rows))
except Exception as e:
    print("KIND 실패", e)
if len(rows) < 1000:
    try:  # 2) FinanceDataReader
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "finance-datareader"], check=False)
        import FinanceDataReader as fdr
        df = fdr.StockListing("KRX")
        rows = [{"name": r["Name"], "code": str(r["Code"]).zfill(6), "market": r.get("Market", "")} for _, r in df.iterrows()]
        print("FDR:", len(rows))
    except Exception as e:
        print("FDR 실패", e)
if len(rows) >= 1000:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["name", "code", "market"]); w.writeheader(); w.writerows(rows)
    open(STAMP, "w").write(dt.date.today().isoformat())
    print("저장", len(rows))
else:
    print("종목 목록 확보 실패 - 기존 파일 유지")
