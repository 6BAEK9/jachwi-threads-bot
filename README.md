# 자취템 스레드 자동화

한 번 설정하면 **글 게시 → 카드 이미지 첨부 → 첫 댓글 링크 → 성과 기록 → 주간 TOP 5**까지 봇이 합니다.
Threads 공식 API로 **내 계정의 내 글에만** 동작합니다.

## 봇이 하는 일 / 내가 하는 일

| 일 | 누가 |
| --- | --- |
| 상품 선정·리뷰 정리·글·카드 이미지 (1주 분량) | Claude가 미리 만들어 `posts.csv`, `cards/`에 넣음 |
| 파트너스 링크 생성 → `posts.csv` 첫 댓글 칸에 붙여넣기 | **나** (주 1회 5분, 링크는 본인 계정에서만 생성 가능) |
| 하루 5개 게시: 일반 글 08:30·12:30·18:00·22:30, 상품 글 20:30 (카드 2장 캐러셀) | 봇 |
| 게시 직후 첫 댓글에 파트너스 링크 | 봇 |
| 매일 자정 조회수·좋아요·댓글 기록 | 봇 |
| 일요일 TOP 5 순위 자동 작성·게시 | 봇 |
| 내 글에 달린 댓글 답글 | 나 (원하면 생략 가능) |

다른 계정에 댓글·팔로우·좋아요를 다는 자동화는 넣지 않았습니다 (스팸 판정·계정 제한 위험).

## 1회 설정 (약 30분)

1. **Meta 개발자 앱**: developers.facebook.com → 앱 만들기 → 사용 사례 "Threads API 액세스".
   권한: `threads_basic`, `threads_content_publish`, `threads_manage_insights`, `threads_manage_replies`, `threads_read_replies`.
2. 앱 역할 → **Threads 테스터**에 내 스레드 계정 추가 → 스레드 앱 설정 › 계정 › 웹사이트 권한 › 초대에서 수락. (내 계정에만 쓰면 앱 검수 불필요)
3. **장기 액세스 토큰**(60일) 발급.
4. GitHub에 **공개(public) 저장소**를 만들고 이 폴더 전체를 올림.
   카드 이미지를 Threads가 가져가려면 공개 주소가 필요해서 공개 저장소를 씁니다. 토큰은 Secret에 들어가서 공개되지 않습니다.
   (비공개로 두고 싶으면 이미지를 다른 공개 호스팅에 올리고 Secret이 아닌 변수 `IMAGE_BASE_URL`을 지정)
5. 저장소 Settings › Secrets and variables › Actions에 `THREADS_ACCESS_TOKEN` 등록.
6. Actions 탭에서 `threads-bot` → Run workflow로 한 번 실행해 오류 없는지 확인.

토큰은 60일마다 만료됩니다. 50일쯤 됐을 때 내 컴퓨터에서 아래로 갱신해 Secret을 바꾸세요.

```
curl "https://graph.threads.net/refresh_access_token?grant_type=th_refresh_token&access_token=지금토큰"
```

## 매주 할 일 (5분)

1. 쿠팡 파트너스에서 그 주 상품 링크 만들기
2. GitHub 웹에서 `posts.csv` 열기 → 연필 버튼 → 각 상품 행의 `[파트너스 링크]`를 실제 링크로 바꾸고 커밋
3. 끝. 링크가 없는 상품 글은 봇이 게시하지 않고 기다립니다.

시작이 늦어졌으면 `python threads_bot.py shift 2026-12-18`처럼 실행해 남은 글 날짜를 통째로 미루세요.
예정 시각에서 6시간 넘게 지난 글은 한꺼번에 올라가지 않도록 `지남`으로 건너뜁니다.

## 안전장치

- 첫 줄이 대가성 문구가 아니거나, 본문에 링크·`[ ]` 자리표시·해시태그 2개 이상·500자 초과가 있으면 게시하지 않음
- 상품 글은 카드 이미지가 있어야 게시, 첫 댓글은 글마다 한 번만
- `python threads_bot.py check`로 API 호출 없이 규칙만 검사

## 파일

- `threads_bot.py` 봇 (표준 라이브러리만 사용)
- `posts.csv` 게시 일정과 기록. 상태: `예약` · `게시됨` · `지남` · `확인 필요`
- `cards.json` + `make_cards.py` 카드 이미지 생성기 (`pip install pillow` 후 실행). 상품 사진 대신 텍스트 카드를 써서 저작권 문제 없음
- `fonts/` Pretendard 글꼴 (SIL Open Font License)
