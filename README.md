# econ-news

경제·증권 뉴스 자동 수집 창고 (깃허브 Actions로 10분마다 실행, 공개 저장소라 무료)

- 수집: 네이버 증권 속보, 매일경제 증권, 연합뉴스 경제·마켓, DART 오늘의 공시
- `data/news/날짜.jsonl` : 기사 1건 = 1줄 (제목, 링크, 언론사, 시각, 종목·재료종류·테마·시간대 꼬리표)
- `data/daily/날짜.json` : 일별 종목·테마 언급 집계
- `data/memos/날짜.md` : Claude 뉴스 보고서가 남긴 "큰 재료" 판단 메모
- 분류 단어 목록: `news/rules.py`
- 조회 도구: `python news/view.py check | report | jongga`
