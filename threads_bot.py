#!/usr/bin/env python3
"""자취템 스레드 운영 봇 (Threads 공식 API만 사용)

하는 일 (본인 계정, 본인 글에만):
  autocomment : 앱에서 직접 올린 상품 글을 찾아 첫 댓글(파트너스 링크)을 한 번만 단다
  publish     : posts.csv 에서 '예약' 상태이고 시간이 된 글을 게시한다 (카드 이미지 캐러셀 + 첫 댓글)
                총정리 글의 {ranking} 은 그 주 상품 글의 조회수·댓글 수로 자동 채운다
  insights    : 게시된 글의 조회수·좋아요·댓글·리포스트를 posts.csv 에 기록한다
  replies     : 최근 14일 내 내 글에 달린 새 댓글을 replies.csv 에 모은다 (답장 후보는 Claude가 채움)
  answer      : replies.csv 에서 '승인' 상태인 답장만 그 댓글에 단다
  run         : publish → autocomment → insights 순서로 모두 실행
  check       : posts.csv 규칙 검사만 (API 호출 없음)
  shift 날짜  : 아직 안 올린 글 전체를 그 날짜부터 시작하도록 민다 (예: shift 2026-12-18)

하지 않는 일: 다른 사람 글에 댓글, 승인 안 된 답장, 팔로우/좋아요 자동화, 같은 글 반복 게시.
환경변수: THREADS_ACCESS_TOKEN (필수), THREADS_USER_ID (선택, 없으면 me)
표준 라이브러리만 사용합니다.
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://graph.threads.com/v1.0"
KST = dt.timezone(dt.timedelta(hours=9))
CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "posts.csv")
AD_LINE = "(광고) 이 글은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
FIELDS = ["date", "time", "type", "short", "match_key", "text", "first_comment", "topic_tag", "image_urls",
          "status", "post_id", "permalink", "comment_id", "views", "likes", "replies", "reposts",
          "insights_at"]
REPLIES_PATH = os.path.join(os.path.dirname(CSV_PATH), "replies.csv")
REPLY_FIELDS = ["reply_id", "post_id", "post_short", "username", "text", "timestamp", "status",
                "options", "answer", "answer_id"]
LINK_RE = re.compile(r"https?://|www\.|coupa\.ng|link\.coupang", re.I)
PLACEHOLDER_RE = re.compile(r"\[[^\]]*\]")


def image_url(u):
    """cards/x.png 같은 상대 경로를 공개 URL로 바꾼다 (공개 GitHub 저장소의 raw 주소)."""
    if u.startswith("http"):
        return u
    base = os.environ.get("IMAGE_BASE_URL")
    if not base:
        repo = os.environ.get("GITHUB_REPOSITORY")
        ref = os.environ.get("GITHUB_REF_NAME", "main")
        if not repo:
            raise RuntimeError("이미지 주소를 만들 수 없음: IMAGE_BASE_URL 또는 GITHUB_REPOSITORY 필요")
        base = f"https://raw.githubusercontent.com/{repo}/{ref}"
    return base.rstrip("/") + "/" + u.lstrip("/")


def fill_ranking(r, rows):
    """총정리 글: 지난 7일 상품 글을 조회수, 댓글 수 순으로 정렬해 {ranking} 을 채운다."""
    if "{ranking}" not in r["text"]:
        return True
    end = dt.date.fromisoformat(r["date"])
    week = [x for x in rows if x["type"] == "상품" and x["post_id"]
            and end - dt.timedelta(days=7) <= dt.date.fromisoformat(x["date"]) < end]
    if len(week) < 3:
        print(f"총정리 보류: 이번 주 게시된 상품 글이 {len(week)}개뿐")
        return False
    num = lambda v: int(v) if str(v).isdigit() else 0
    week.sort(key=lambda x: (num(x["views"]), num(x["replies"])), reverse=True)
    top = week[:5]
    lines = [f"{len(top) - i}위 {x['short'] or x['match_key'][:20]}" for i, x in enumerate(reversed(top))]
    lines[-1] += " - 반응 제일 좋았음"
    r["text"] = r["text"].replace("{ranking}", "\n".join(lines))
    return True


def token():
    t = os.environ.get("THREADS_ACCESS_TOKEN")
    if not t:
        sys.exit("THREADS_ACCESS_TOKEN 환경변수가 없습니다.")
    return t


def uid():
    return os.environ.get("THREADS_USER_ID") or "me"


def call(method, path, **params):
    params["access_token"] = token()
    data = None
    url = f"{API}/{path}"
    if method == "GET":
        url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise RuntimeError(f"{method} {path} 실패 ({e.code}): {body}") from None


def load():
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in FIELDS:
            r.setdefault(k, "")
    return rows


def save(rows):
    tmp = CSV_PATH + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, CSV_PATH)


def problems(r):
    """키트 규칙 위반을 찾는다. 빈 리스트면 통과."""
    out = []
    text = r["text"]
    if r["type"] in ("상품", "총정리") and not text.startswith(AD_LINE):
        out.append("첫 줄이 대가성 문구가 아님")
    if LINK_RE.search(text):
        out.append("본문에 링크가 있음 (링크는 첫 댓글에만)")
    if PLACEHOLDER_RE.search(text):
        out.append("본문에 [ ] 자리표시가 남아 있음")
    if len(text.encode("utf-8")) > 1500 or len(text) > 500:
        out.append("500자 초과")
    if text.count("#") > 1:
        out.append("해시태그는 1개만")
    if r["type"] == "상품":
        fc = r["first_comment"]
        if PLACEHOLDER_RE.search(fc) or not LINK_RE.search(fc):
            out.append("첫 댓글에 파트너스 링크가 아직 없음")
    return out


def sched(r):
    try:
        return dt.datetime.fromisoformat(f"{r['date']}T{r['time'] or '20:30'}").replace(tzinfo=KST)
    except ValueError:
        return None


def due(r, now):
    t = sched(r)
    return t is not None and t <= now


def wait_ready(cid, tries=10):
    for _ in range(tries):
        s = call("GET", cid, fields="status,error_message")
        if s.get("status") == "FINISHED":
            return
        if s.get("status") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"컨테이너 오류: {s}")
        time.sleep(15)
    raise RuntimeError("컨테이너가 준비되지 않음")


def create_and_publish(**params):
    if params.get("topic_tag") == "":
        params.pop("topic_tag")
    cid = call("POST", f"{uid()}/threads", **params)["id"]
    time.sleep(30)  # 공식 문서 권장 대기
    wait_ready(cid)
    return call("POST", f"{uid()}/threads_publish", creation_id=cid)["id"]


def post_comment(r):
    cid = create_and_publish(media_type="TEXT", text=r["first_comment"], reply_to_id=r["post_id"])
    r["comment_id"] = cid
    print(f"  첫 댓글 작성: {r['match_key'][:30]}")


def cmd_publish(rows):
    now = dt.datetime.now(KST)
    failed = 0
    for r in rows:
        try:
            _publish_one(r, rows, now)
        except RuntimeError as e:
            failed += 1
            print(f"실패 {r['date']} {r['time']} {r['match_key'][:20]}: {e}")
    if failed:
        sys.exit(f"{failed}개 글 게시 실패 (다음 실행 때 다시 시도)")


def _publish_one(r, rows, now):
    if True:
        if r["status"] != "예약" or not due(r, now):
            return
        if now - sched(r) > dt.timedelta(hours=6):
            # 봇이 늦게 켜졌을 때 밀린 글을 한꺼번에 올리지 않도록 (스팸 방지)
            print(f"지남 {r['date']} {r['match_key'][:20]}: 예정 시각에서 6시간 넘게 지나 건너뜀. 날짜를 바꾸고 상태를 '예약'으로 돌리면 다시 게시")
            r["status"] = "지남"
            return
        if r["type"] == "총정리":
            cmd_insights(rows, quiet=True)
            if not fill_ranking(r, rows):
                return
        bad = problems(r)
        if bad == ["첫 댓글에 파트너스 링크가 아직 없음"]:
            print(f"대기 {r['date']} {r['match_key'][:20]}: 파트너스 링크를 넣으면 다음 실행 때 게시")
            return
        if bad:
            print(f"멈춤 {r['date']} {r['match_key'][:20]}: {', '.join(bad)}")
            r["status"] = "확인 필요"
            return
        imgs = [image_url(u.strip()) for u in r["image_urls"].split("|") if u.strip()]
        if r["type"] == "상품" and not imgs:
            print(f"멈춤 {r['date']}: 상품 글에 카드 이미지가 없음")
            r["status"] = "확인 필요"
            return
        if len(imgs) == 0:
            pid = create_and_publish(media_type="TEXT", text=r["text"], topic_tag=r["topic_tag"])
        elif len(imgs) == 1:
            pid = create_and_publish(media_type="IMAGE", image_url=imgs[0], text=r["text"], topic_tag=r["topic_tag"])
        else:
            kids = [call("POST", f"{uid()}/threads", media_type="IMAGE", image_url=u, is_carousel_item="true")["id"]
                    for u in imgs[:20]]
            time.sleep(30)
            for k in kids:
                wait_ready(k)
            pid = create_and_publish(media_type="CAROUSEL", children=",".join(kids), text=r["text"],
                                     topic_tag=r["topic_tag"])
        # 게시되자마자 기록부터 남긴다 (중복 게시 방지)
        r["post_id"], r["status"] = pid, "게시됨"
        save(rows)
        print(f"게시: {r['date']} {r['match_key'][:30]}")
        try:
            r["permalink"] = call("GET", pid, fields="permalink").get("permalink", "")
            save(rows)
        except RuntimeError as e:
            print(f"  permalink 조회 실패 (게시는 됨): {e}")
        if r["type"] == "상품" and not r["comment_id"]:
            try:
                post_comment(r)
                save(rows)
            except RuntimeError as e:
                print(f"  첫 댓글 실패, 다음 실행 때 다시 시도: {e}")


def norm(s):
    return re.sub(r"\s+", "", s or "")


def my_recent_posts(limit=25):
    data = call("GET", f"{uid()}/threads", fields="id,text,permalink,timestamp,is_reply", limit=limit)
    return [p for p in data.get("data", []) if not p.get("is_reply")]


def cmd_autocomment(rows):
    """앱에서 올린 글을 match_key(둘째 문단 첫 문장)로 찾아 첫 댓글을 단 번만 단다."""
    waiting = [r for r in rows if r["type"] == "상품" and r["status"] in ("앱에서 게시", "게시됨") and not r["comment_id"]]
    if not waiting:
        return
    posts = my_recent_posts()
    for r in waiting:
        fc = r["first_comment"]
        if PLACEHOLDER_RE.search(fc) or not LINK_RE.search(fc):
            print(f"보류 {r['date']}: 첫 댓글에 파트너스 링크를 먼저 넣으세요")
            continue
        if not r["post_id"]:
            key = norm(r["match_key"])
            hit = next((p for p in posts if key and key in norm(p.get("text"))), None)
            if not hit:
                continue  # 아직 안 올림
            if not (hit.get("text") or "").startswith(AD_LINE):
                print(f"경고 {r['date']}: 올린 글 첫 줄에 대가성 문구가 없습니다. 댓글 달지 않음 (글을 먼저 고치세요)")
                continue
            r["post_id"], r["permalink"], r["status"] = hit["id"], hit.get("permalink", ""), "게시됨"
        post_comment(r)
        save(rows)


def cmd_insights(rows, quiet=False):
    now = dt.datetime.now(KST).isoformat(timespec="minutes")
    for r in rows:
        if not r["post_id"]:
            continue
        try:
            data = call("GET", f"{r['post_id']}/insights", metric="views,likes,replies,reposts")
        except RuntimeError as e:
            print(f"인사이트 실패 {r['date']}: {e}")
            continue
        for m in data.get("data", []):
            vals = m.get("values") or [{}]
            v = m.get("total_value", {}).get("value", vals[0].get("value", ""))
            if m.get("name") in ("views", "likes", "replies", "reposts"):
                r[m["name"]] = v
        r["insights_at"] = now
    save(rows)
    if not quiet:
        print("인사이트 기록 완료")


# ---------------- 댓글 답장 (사람이 고른 답장만 게시) ----------------
# replies.csv status: 새 댓글 → 후보 작성(Claude가 options 채움) → 승인(answer 확정) → 답장함 / 건너뜀

def load_replies():
    if not os.path.exists(REPLIES_PATH):
        return []
    with open(REPLIES_PATH, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in REPLY_FIELDS:
            r.setdefault(k, "")
    return rows


def save_replies(reps):
    tmp = REPLIES_PATH + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=REPLY_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(reps)
    os.replace(tmp, REPLIES_PATH)


def cmd_replies(rows, days=14):
    reps = load_replies()
    seen = {x["reply_id"] for x in reps}
    mine = {x["answer_id"] for x in reps if x["answer_id"]}
    me = call("GET", uid(), fields="username").get("username", "")
    today = dt.datetime.now(KST).date()
    added = 0
    for r in rows:
        if not r["post_id"] or (today - dt.date.fromisoformat(r["date"])).days > days:
            continue
        try:
            data = call("GET", f"{r['post_id']}/conversation",
                        fields="id,text,username,timestamp,hide_status", reverse="false")
        except RuntimeError as e:
            print(f"댓글 조회 실패 {r['date']}: {e}")
            continue
        for c in data.get("data", []):
            if (c["id"] in seen or c["id"] in mine or c["id"] == r["comment_id"]
                    or c.get("username") == me or c.get("hide_status") not in (None, "NOT_HUSHED", "UNHUSHED")):
                continue
            reps.append({"reply_id": c["id"], "post_id": r["post_id"],
                         "post_short": r["short"] or r["text"].splitlines()[0][:30],
                         "username": c.get("username", ""), "text": c.get("text", ""),
                         "timestamp": c.get("timestamp", ""), "status": "새 댓글"})
            seen.add(c["id"])
            added += 1
    save_replies(reps)
    print(f"새 댓글 {added}개")


def answer_problems(a):
    bad = []
    if not a.strip():
        bad.append("답장 비어 있음")
    if len(a) > 500:
        bad.append(f"{len(a)}자 (500자 초과)")
    if LINK_RE.search(a):
        bad.append("답장에 링크")
    if PLACEHOLDER_RE.search(a):
        bad.append("[ ] 빈칸")
    return bad


def cmd_answer():
    reps = load_replies()
    failed = 0
    for x in reps:
        if x["status"] != "승인" or x["answer_id"]:
            continue
        bad = answer_problems(x["answer"])
        if bad:
            x["status"] = "확인 필요"
            print(f"답장 보류 @{x['username']}: {', '.join(bad)}")
            continue
        try:
            x["answer_id"] = create_and_publish(media_type="TEXT", text=x["answer"], reply_to_id=x["reply_id"])
            x["status"] = "답장함"
            print(f"답장 완료 @{x['username']}")
        except RuntimeError as e:
            failed += 1
            print(f"답장 실패 @{x['username']}: {e}")
        save_replies(reps)
    if failed:
        sys.exit(f"{failed}개 답장 실패 (다음 실행 때 다시 시도)")


def cmd_check(rows):
    ok = True
    for r in rows:
        bad = problems(r) if r["status"] not in ("게시됨",) else []
        for u in (r["image_urls"].split("|") if r["image_urls"] else []):
            u = u.strip()
            if u and not u.startswith("http") and not os.path.exists(os.path.join(os.path.dirname(CSV_PATH), u)):
                bad.append(f"이미지 파일 없음: {u}")
        if bad:
            ok = False
            print(f"{r['date']} {r['type']} {r['match_key'][:25]}: {', '.join(bad)}")
    print("모두 통과" if ok else "위 항목을 고쳐야 자동 게시·댓글이 진행됩니다")


def cmd_shift(rows, start):
    """아직 안 올린 글 전체를 날짜 간격 그대로 start 날짜부터 시작하도록 민다."""
    todo = [r for r in rows if r["status"] in ("예약", "지남", "확인 필요")]
    if not todo:
        return print("밀 글이 없음")
    first = min(dt.date.fromisoformat(r["date"]) for r in todo)
    off = dt.date.fromisoformat(start) - first
    for r in todo:
        r["date"] = (dt.date.fromisoformat(r["date"]) + off).isoformat()
        if r["status"] == "지남":
            r["status"] = "예약"
    save(rows)
    print(f"{len(todo)}개 글을 {off.days:+d}일 이동, 첫 글 {start}")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    rows = load()
    if cmd == "shift":
        return cmd_shift(rows, sys.argv[2])
    if cmd == "check":
        return cmd_check(rows)
    if cmd == "replies":
        return cmd_replies(rows)
    if cmd == "answer":
        return cmd_answer()
    if cmd in ("publish", "run"):
        cmd_publish(rows)
    if cmd in ("autocomment", "run"):
        cmd_autocomment(rows)
    if cmd in ("insights", "run"):
        cmd_insights(rows)
    save(rows)


if __name__ == "__main__":
    main()
