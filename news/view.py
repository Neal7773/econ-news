# Claude가 보고서/종가매매 리포트를 쓸 때 쓰는 조회 도구 (표준 라이브러리만 사용)
# 사용법:
#   python news/view.py check                 -> 지금 보고서를 낼 시각인지(RUN/SKIP)와 조회 구간
#   python news/view.py report [--since "YYYY-MM-DD HH:MM"]  -> 직전 보고서 이후 기사(정리용)
#   python news/view.py jongga                -> 종가매매용: 오늘 전체 + 애프터마켓 + 종목 5일 추이 + 테마 흐름 + 메모
import os, sys, json, glob, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST).replace(tzinfo=None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
P = lambda s: dt.datetime.strptime(s, "%Y-%m-%d %H:%M")


def trading(d):
    return d.weekday() < 5 and d.strftime("%Y-%m-%d") not in rules.KRX_HOLIDAYS


def slots_around(now):
    out = []
    for k in range(-4, 2):
        d = (now + dt.timedelta(days=k)).date()
        base = dt.datetime(d.year, d.month, d.day)
        hours = [(7, 30), (11, 30), (15, 30), (19, 30)] if trading(base) else [(12, 0)]
        out += [base.replace(hour=h, minute=m) for h, m in hours]
        out.append(base + dt.timedelta(days=1))  # 그날 밤 24:00
    return sorted(set(out))


def window(now=NOW):
    s = slots_around(now)
    near = min(s, key=lambda x: abs((x - now).total_seconds()))
    if abs((near - now).total_seconds()) > 50 * 60:
        return None, None, None
    prev = s[s.index(near) - 1]
    return near, prev, now


def refresh():
    """깃허브 예약 수집이 늦을 때를 대비: 수집을 직접 요청(push)하고 새 데이터가 올 때까지 최대 3분 대기"""
    import subprocess, time
    def git(*a):
        return subprocess.run(["git", "-c", "user.name=news-kick", "-c", "user.email=news-kick@users.noreply.github.com", *a],
                              cwd=ROOT, capture_output=True, text=True, timeout=60)
    lr = os.path.join(DATA, "last_run.txt")
    first = lambda: open(lr, encoding="utf-8").readline().strip() if os.path.exists(lr) else ""
    try:
        git("pull", "-q", "--rebase")
        before = first()
        # 마지막 수집이 12분 이내면 요청 생략
        try:
            t = P(before[:16])
            if (NOW - t).total_seconds() < 12 * 60:
                print(f"수집 상태: 최신({before[:16]})"); return
        except Exception:
            pass
        open(os.path.join(ROOT, "news", "kick.txt"), "w").write(NOW.strftime("%Y-%m-%d %H:%M:%S"))
        git("add", "news/kick.txt"); git("commit", "-q", "-m", "수집 요청")
        r = git("push", "-q")
        if r.returncode != 0:
            git("pull", "-q", "--rebase"); r = git("push", "-q")
        if r.returncode != 0:
            print(f"수집 상태: 요청 실패(마지막 수집 {before[:16]})"); return
        for _ in range(18):
            time.sleep(10)
            git("pull", "-q", "--rebase")
            if first() != before:
                print(f"수집 상태: 방금 갱신({first()[:16]})"); return
        print(f"수집 상태: 대기 시간초과(마지막 수집 {first()[:16]})")
    except Exception as e:
        print(f"수집 상태: 확인 실패({type(e).__name__})")


def load(days):
    rows = []
    for d in days:
        p = os.path.join(DATA, "news", f"{d}.jsonl")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                rows += [json.loads(l) for l in f if l.strip()]
    return rows


def press_count(rows):
    m = {}
    for x in rows:
        if not x.get("noise"): m.setdefault(x["cluster"], set()).add(x.get("press") or x["source"])
    return {k: len(v) for k, v in m.items()}


def groups(rows, allrows):
    pc = press_count(allrows)
    g = {}
    for x in rows:
        if x.get("noise") or x["source"] == "DART": continue
        c = g.setdefault(x["cluster"], {"t": x["title"], "l": x["link"], "time": x["pub"][11:16], "k": set(), "s": set(), "th": set(),
                                        "sc": 0, "sess": x["session"], "n": pc.get(x["cluster"], 1)})
        c["k"] |= set(x["kinds"]); c["s"] |= set(x["stocks"]); c["th"] |= set(x["themes"]); c["sc"] = max(c["sc"], x["score"])
    for c in g.values():
        c["sc"] = round(c["sc"] + min(c["n"] - 1, 5) * 1.5, 1)
    return sorted(g.values(), key=lambda c: (-c["sc"], c["time"]))


def line(c):
    k = "/".join(sorted(c["k"])) or "-"
    s = ",".join(sorted(c["s"])) or "-"
    th = ",".join(sorted(c["th"])) or "-"
    return f"[{c['sc']}] {c['time']} {c['sess']} | {c['t']} | 언론사{c['n']} | 재료:{k} | 종목:{s} | 테마:{th} | {c['l']}"


def dart_lines(rows):
    out = []
    for x in rows:
        if x["source"] == "DART" and not x.get("noise"):
            out.append(f"{x['pub'][11:16]} | {x['title']} | {x['link']}")
    return out


GOOD_DART = ["소각", "자기주식취득", "자기주식 취득", "자기주식취득신탁", "단일판매", "공급계약", "무상증자", "최대주주변경",
             "공개매수", "기술이전", "품목허가", "현금ㆍ현물배당", "현금배당", "타법인주식및출자증권취득", "영업양수"]
BAD_DART = ["유상증자", "전환사채", "신주인수권", "교환사채", "감자", "상장폐지", "거래정지", "횡령", "배임", "회생", "부도", "자기주식처분", "해지", "영업양도"]


def good_dart_lines(rows):
    """호재성 공시(자사주 소각·취득, 공급계약, 무상증자, 배당 등)만 따로 모음. 악재 단어가 있으면 제외."""
    out = []
    for x in rows:
        if x["source"] != "DART" or x.get("noise"): continue
        t = x["title"].replace(" ", "")
        if any(b in t for b in BAD_DART): continue
        if any(n in t for n in ["담보제공", "소유주식변동", "주주명부폐쇄", "기재정정", "취소"]) and "소각" not in t: continue
        if any(g.replace(" ", "") in t for g in GOOD_DART):
            out.append(f"{x['pub'][11:16]} | {x['title']} | {x['link']}")
    return out


def theme_flow(day):
    files = sorted(glob.glob(os.path.join(DATA, "daily", "*.json")))
    today = os.path.join(DATA, "daily", f"{day}.json")
    past = [f for f in files if f < today][-5:]
    cur = json.load(open(today, encoding="utf-8"))["theme_mentions"] if os.path.exists(today) else {}
    avg = {}
    for f in past:
        for k, v in json.load(open(f, encoding="utf-8"))["theme_mentions"].items():
            avg[k] = avg.get(k, 0) + v / max(len(past), 1)
    out = []
    for k, v in sorted(cur.items(), key=lambda x: -x[1])[:12]:
        a = avg.get(k, 0)
        out.append(f"{k}: 오늘 {v}건 / 최근{len(past)}일 평균 {a:.1f}건" + (f" (x{v / a:.1f})" if a >= 1 else " (비교자료 부족)"))
    return out


def stock_trend(day):
    files = sorted(glob.glob(os.path.join(DATA, "daily", "*.json")))
    files = [f for f in files if f <= os.path.join(DATA, "daily", f"{day}.json")][-5:]
    hist = [json.load(open(f, encoding="utf-8"))["stock_mentions"] for f in files]
    if not hist: return []
    today = hist[-1]
    out = []
    for s, n in list(today.items())[:35]:
        days = sum(1 for h in hist if h.get(s))
        tot = sum(h.get(s, 0) for h in hist)
        out.append(f"{s}: 오늘 {n}건 | 최근{len(hist)}일 중 {days}일 보도, 합계 {tot}건")
    return out


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "report"
    if mode == "check":
        near, prev, now = window()
        if not near:
            print("SKIP (지금은 보고서 시각이 아님)"); return
        refresh()
        print(f"RUN 보고서시각={near:%Y-%m-%d %H:%M} 구간={prev:%Y-%m-%d %H:%M} ~ {now:%Y-%m-%d %H:%M} "
              f"{'평일' if trading(near - dt.timedelta(minutes=1)) else '휴장일/주말'}")
        print("19:30보고서(애프터마켓 강조)" if (near.hour, near.minute) == (19, 30) else "")
        return

    if mode == "report":
        since = None
        if "--since" in sys.argv: since = P(sys.argv[sys.argv.index("--since") + 1])
        if not since:
            near, prev, _ = window()
            since = prev or NOW - dt.timedelta(hours=2)
        days = sorted({(since + dt.timedelta(days=i)).strftime("%Y-%m-%d") for i in range((NOW - since).days + 2)})
        allrows = load(days)
        rows = [x for x in allrows if P(x["seen"]) > since]
        noise = sum(1 for x in rows if x.get("noise"))
        gs = groups(rows, allrows)
        print(f"# 구간 {since:%m-%d %H:%M} ~ {NOW:%m-%d %H:%M} | 수집 {len(rows)}건, 제외 {noise}건, 묶은 뒤 {len(gs)}건")
        print("# 형식: [점수] 시각 시간대 | 제목 | 같은내용 보도 언론사수 | 재료 | 종목 | 테마 | 링크")
        g = good_dart_lines(rows)
        print(f"\n# ★호재 공시 {len(g)}건 (자사주 소각·취득, 공급계약, 무상증자, 배당 등 - 보고서 맨 위 '호재 공시' 섹션용, 최대 10건 선별)"); print("\n".join(g[:40]))
        print()
        for c in gs[:45]: print(line(c))
        if len(gs) > 45: print(f"# (점수 낮은 {len(gs) - 45}건 생략)")
        d = dart_lines(rows)
        print(f"\n# DART 주요 공시 {len(d)}건"); print("\n".join(d[:25]))
        print("\n# 테마 흐름(오늘 누적)"); print("\n".join(theme_flow(NOW.strftime('%Y-%m-%d'))))
        return

    if mode == "refresh":
        refresh(); return

    if mode == "jongga":
        refresh()
        day = NOW.strftime("%Y-%m-%d")
        yday = (NOW - dt.timedelta(days=1)).strftime("%Y-%m-%d")
        allrows = load([yday, day])
        start = NOW.replace(hour=0, minute=0) - dt.timedelta(hours=4)  # 전날 20시 이후~지금
        rows = [x for x in allrows if P(x["pub"]) >= start]
        gs = groups(rows, allrows)
        after = [c for c in gs if c["sess"] == "애프터마켓" or "시간외" in c["k"]]
        print(f"# 종가매매용 뉴스창고 요약 ({start:%m-%d %H:%M} ~ {NOW:%m-%d %H:%M}) 묶은 기사 {len(gs)}건")
        print("\n## 애프터마켓·시간외 관련(먼저 볼 것)"); print("\n".join(line(c) for c in after[:20]) or "(없음)")
        print("\n## 오늘 큰 재료 후보(점수순 상위)"); print("\n".join(line(c) for c in gs[:45]))
        print("\n## ★호재 공시(자사주 소각·취득, 공급계약, 무상증자, 배당 등)"); print("\n".join(good_dart_lines(rows)[:40]) or "(없음)")
        print("\n## DART 주요 공시"); print("\n".join(dart_lines(rows)[:40]) or "(없음)")
        print("\n## 종목별 보도 추이(재료 지속성 참고)"); print("\n".join(stock_trend(day)))
        print("\n## 테마 흐름(오늘 vs 최근 평균)"); print("\n".join(theme_flow(day)))
        mp = os.path.join(DATA, "memos", f"{day}.md")
        print("\n## 오늘 뉴스 보고서의 큰 재료 판단 메모")
        print(open(mp, encoding="utf-8").read() if os.path.exists(mp) else "(아직 없음)")
        return


if __name__ == "__main__":
    main()
