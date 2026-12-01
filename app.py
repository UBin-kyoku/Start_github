# 실행: run.bat 더블클릭 (또는 py -3.14 -m streamlit run app.py)
# 화면(UI) 담당. AI 호출은 ai.py, 저장은 db.py
import html
import itertools
import math
import os
import random
import re
import time
from datetime import datetime, timedelta

import streamlit as st

import ai
import db

MIN_DELAY, MAX_DELAY = 0.8, 1.5  # 답변 전 "입력 중..." 텀(초)
USER_AVATAR, BOT_AVATAR = "🙂", "🍽️"
EAT_LOCK_MINUTES = 10  # "이거 먹을게"로 하나를 고른 뒤 다시 고를 수 있을 때까지(분)
RETRY_TEXT = "방금 추천한 메뉴 말고 다른 걸로 추천해줘"
PLACEHOLDER = "예: 혼밥인데 빨리 먹을 거"
WELCOMES = [
    "오늘 뭐 먹지? 고민은 짧게, 결정은 제가 도와드릴게요.",
    "메뉴 고민 그만! 지금 상황을 한마디만 말해주세요.",
    "배고픈데 메뉴가 안 떠오르나요? 3초 만에 골라드릴게요.",
    "혼밥, 배달, 가볍게… 아무 힌트나 주시면 바로 정해드려요.",
    "고민하는 시간도 아까워요. 지금 떠오르는 대로 말해주세요.",
]

st.set_page_config(page_title="3초 메뉴 결정 챗봇", page_icon="🍽️")
st.title("🍽️ 3초 메뉴 결정 챗봇")
st.caption("뭐 먹을지 고민될 때, 상황만 말해주면 바로 골라드려요.")

if not os.getenv("OPENAI_API_KEY"):
    st.error("`.env` 파일에 `OPENAI_API_KEY=키값` 을 넣고 다시 실행해주세요.")
    st.stop()

db.init_db()
client = ai.make_client()
ss = st.session_state
history = ss.setdefault("history", [])
ss.setdefault("pending", False)  # 답변을 기다리는 중인지
ss.setdefault("welcome", random.choice(WELCOMES))  # rerun마다 바뀌지 않게 한 번만 고른다
ss.setdefault("eaten_now", {})  # "이거 먹을게"를 누른 카드 key → 먹은 기록 id
if not isinstance(ss.eaten_now, dict):  # 이전 버전(list)으로 열려 있던 세션 대비
    ss.eaten_now = {}
ss.setdefault("notices", [])  # rerun 뒤에 보여줄 알림

# 브라우저 자동 번역 막기: Streamlit 페이지는 lang="en"이라 Chrome/Edge가 한국어 글자까지
# "번역"해서 바꿔버린다 (예: "우울해" → "두루해", "이거 먹을게" → "먹어요")
st.html("""<script>
const root = window.parent.document.documentElement;
root.lang = "ko";
root.setAttribute("translate", "no");
root.classList.add("notranslate");
const head = window.parent.document.head;
if (!head.querySelector('meta[name="google"]')) {
    const meta = window.parent.document.createElement("meta");
    meta.name = "google";
    meta.content = "notranslate";
    head.appendChild(meta);
}

// 반응형 높이 맞춤: 실제 화면 높이를 재서 첫 화면은 정중앙에, 대화창은 입력창 바로 위까지 채운다
// (창 크기 변경·화면 전환에도 계속 맞추도록 주기적으로 다시 계산)
if (!window.__menuFit) {
    window.__menuFit = true;
    const doc = window.parent.document;
    const fit = () => {
        const H = window.parent.innerHeight;
        const hero = doc.querySelector(".st-key-hero");
        if (hero) {
            const top = hero.getBoundingClientRect().top;
            const kids = hero.children;
            const contentH = kids.length
                ? kids[kids.length - 1].getBoundingClientRect().bottom - kids[0].getBoundingClientRect().top : 0;
            // 정렬 기능에 기대지 않고 위쪽 여백을 직접 계산: 내용의 가운데 = 화면 높이의 가운데
            hero.style.setProperty("justify-content", "flex-start", "important");
            hero.style.boxSizing = "border-box";
            hero.style.height = Math.max(H - top - 8, 220) + "px";
            hero.style.paddingBottom = "0px";
            hero.style.paddingTop = Math.max(0, H / 2 - top - contentH / 2) + "px";
        }
        const chat = doc.querySelector(".st-key-chatbox");
        if (chat) {
            const bottom = doc.querySelector('[data-testid="stBottom"]');
            const bh = bottom ? bottom.getBoundingClientRect().height : 0;
            const h = Math.max(H - chat.getBoundingClientRect().top - bh - 12, 240);
            chat.style.setProperty("height", h + "px", "important");
        }
    };
    window.parent.addEventListener("resize", fit);
    setInterval(fit, 200);
}
</script>""", unsafe_allow_javascript=True)

# 화면 디자인: 첫 화면, 대화창(테두리 대신 블러), 메신저식 말풍선, 메뉴 카드, 등장 애니메이션
st.html("""<style>
@keyframes heroIn { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: none; } }
@keyframes chatIn { from { opacity: 0; transform: translateY(40px) scale(0.97); } to { opacity: 1; transform: none; } }
/* 페이지 전체 스크롤 없애기 (대화창 안에서만 스크롤). 높이는 위 스크립트가 화면에 맞춰 계산 */
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] { overflow: hidden !important; }
[data-testid="stMainBlockContainer"] { padding-top: 3.5rem; padding-bottom: 0 !important; }
.st-key-hero {
    height: calc(100dvh - 200px); justify-content: center; align-items: center; gap: 1.8rem;
    animation: heroIn 0.6s ease-out; }
.st-key-hero > * { width: min(680px, 100%); }
.hero-text { font-size: 1.9rem; font-weight: 700; line-height: 1.5; text-align: center; }
.st-key-chatbox {
    height: calc(100dvh - 300px); padding: 0.8rem;
    border: none !important; border-radius: 20px;
    background: rgba(255, 255, 255, 0.025);
    box-shadow: 0 0 32px 10px rgba(255, 255, 255, 0.045);
    backdrop-filter: blur(12px);
    animation: chatIn 0.55s cubic-bezier(0.2, 0.8, 0.2, 1); }
[data-testid="stBottom"] { animation: heroIn 0.55s ease-out; }
/* 내 말풍선 (직접 만든 HTML): 글자 길이만큼 늘어나고 최대 70%에서 줄바꿈, 오른쪽 끝선 통일 */
.ububble-row { display: flex; justify-content: flex-end; align-items: flex-start; gap: 0.6rem; }
.ububble {
    max-width: 70%; padding: 0.7rem 1rem; border-radius: 14px; background: rgba(255, 140, 0, 0.16);
    line-height: 1.6; white-space: pre-wrap; word-break: keep-all; overflow-wrap: anywhere; }
.ububble.cancelled { color: gray; }
.ububble .cancel-note { display: block; margin-top: 0.2rem; font-size: 0.8rem; }
.uavatar {
    flex: 0 0 2rem; height: 2rem; display: flex; align-items: center; justify-content: center;
    border-radius: 0.5rem; background: rgba(255, 255, 255, 0.07); font-size: 1.1rem; }
/* 챗봇 말풍선: 좌우 안쪽 여백을 같게 해서 카드가 가운데 균형 있게 들어가도록 */
[class*="st-key-bmsg"] [data-testid="stChatMessage"] {
    max-width: 90%; padding: 1rem 1.25rem; background: rgba(128, 128, 128, 0.10); }
/* 메뉴 카드: 고정 크기 (폭은 3칸 중 1칸, 높이는 여기서 고정), 이름은 위·버튼은 아래 */
[class*="st-key-card_"] {
    height: 118px; justify-content: space-between; border-radius: 14px !important;
    background: rgba(255, 140, 0, 0.06); box-shadow: 0 2px 8px rgba(0, 0, 0, 0.18); }
</style>""")

for notice in ss.notices:
    st.toast(notice)
ss.notices = []


# ---- 콜백 (버튼·입력 시 화면을 다시 그리기 전에 실행) ----
def submit(key):
    # key: 첫 화면 입력창("hero_prompt") 또는 대화 화면 입력창("prompt")
    text = ss[key]
    if text and text.strip():
        history.append({"role": "user", "content": text})
        ss.pending = True


def retry():
    # auto: 직접 입력한 말이 아니므로 싫어하는 음식 추출을 하지 않는다
    history.append({"role": "user", "content": RETRY_TEXT, "auto": True})
    ss.pending = True


def cancel():
    # 답변이 오기 전에 누르면 메시지는 남기되 "취소됨"으로 표시하고 입력창을 다시 연다
    if ss.pending:
        history[-1]["cancelled"] = True
        ss.pending = False
        st.toast("답변을 취소했어요.")


def new_chat():
    history.clear()
    ss.pending = False
    ss.eaten_now = {}
    ss.welcome = random.choice(WELCOMES)


def add_dislike():
    food = ss.new_dislike.strip()
    ss.new_dislike = ""
    if not food:
        return
    # 1차: 너무 길거나 완성된 글자가 없으면 (예: "ㅋㅋㅋ", "!!!") AI에게 묻지 않고 바로 거절
    if len(food) > 20 or not re.search(r"[가-힣A-Za-z]", food):
        st.toast("음식 이름만 추가할 수 있어요. (예: 오이)")
        return
    # 2차: AI가 음식인지 확인하고 이름을 정리 (예: "오이무침 싫음" → 판단 후 기본형)
    try:
        name = ai.check_food(client, food)
    except Exception:
        st.toast("음식인지 확인하지 못했어요. 잠시 후 다시 시도해 주세요.")
        return
    if not name:
        st.toast(f"'{food}'은(는) 음식이 아닌 것 같아요. 음식 이름만 추가할 수 있어요.")
    elif db.add_dislike(name):
        st.toast(f"'{name}'을(를) 못 먹는 음식에 추가했어요.")
    else:
        st.toast("이미 등록된 음식이에요.")


def eat_lock_left():
    """메뉴를 고른 뒤 다시 고를 수 있을 때까지 남은 분 (0이면 선택 가능)."""
    last = db.last_eaten_at()
    if not last:
        return 0
    left = timedelta(minutes=EAT_LOCK_MINUTES) - (datetime.now() - last)
    return max(0, math.ceil(left.total_seconds() / 60))


def eat(menu, key):
    if eat_lock_left():  # 잠긴 동안 눌린 경우 (화면이 오래돼 버튼이 열려 있던 경우 등) 한 번 더 막는다
        st.toast(f"방금 메뉴를 골랐어요. {eat_lock_left()}분 뒤에 다시 고를 수 있어요.")
        return
    ss.eaten_now[key] = db.add_eaten(menu)  # 카드 → 먹은 기록 id
    st.toast(f"'{menu}' 먹은 기록에 저장했어요. {db.RECENT_DAYS}일 동안은 추천에서 빼둘게요.")


# ---- 사이드바: 새 대화, 못 먹는 음식, 먹은 기록 ----
with st.sidebar:
    st.button("🔄 새 대화", on_click=new_chat, width="stretch", disabled=ss.pending)

    st.subheader("🚫 못 먹는 음식")
    with st.form("dislike_form", border=False):
        st.text_input("음식 추가", key="new_dislike", placeholder="예: 오이", label_visibility="collapsed")
        st.form_submit_button("추가", on_click=add_dislike, width="stretch")
    dislike_rows = db.list_dislikes()
    for item_id, food in dislike_rows:
        left, right = st.columns([5, 1], vertical_alignment="center")
        left.write(food)
        right.button("❌", key=f"dis_{item_id}", on_click=db.remove_dislike, args=(item_id,), type="tertiary")
    if not dislike_rows:
        st.caption("대화 중 \"오이 못 먹어\"처럼 말해도 자동으로 저장돼요.")

    st.subheader("🍴 먹은 메뉴 기록")
    eaten_rows = db.list_eaten()
    for item_id, menu, eaten_at in eaten_rows:
        left, right = st.columns([5, 1], vertical_alignment="center")
        left.write(f"{menu} · {eaten_at[5:10].replace('-', '/')}")
        right.button("❌", key=f"eat_del_{item_id}", on_click=db.remove_eaten, args=(item_id,), type="tertiary")
    st.caption(f"최근 {db.RECENT_DAYS}일 안에 먹은 메뉴는 추천에서 빠져요. 기록은 {db.KEEP_DAYS}일 보관돼요.")


# ---- 대화창 ----
def visible_part(text):
    """답변을 받는 중에 보여줄 부분: 첫 마디까지만. 메뉴 줄("- …")이 시작되면 그 뒤는 숨긴다."""
    lines = []
    for line in text.splitlines():
        if line.lstrip().startswith(("-", "*", "•")):
            return "\n".join(lines).strip() + "\n\n:gray[메뉴 고르는 중…]"
        lines.append(line)
    return text


def show_user(msg):
    """내 말풍선을 HTML로 직접 그린다 (오른쪽 정렬, 글자 길이에 맞는 크기). 입력 글자는 escape 처리."""
    text = html.escape(msg["content"].strip())
    if msg.get("cancelled"):
        bubble = f'<div class="ububble cancelled">{text}<span class="cancel-note">🚫 답변 취소됨</span></div>'
    else:
        bubble = f'<div class="ububble">{text}</div>'
    st.html(f'<div class="ububble-row">{bubble}<div class="uavatar">{USER_AVATAR}</div></div>')


def show_reply(content, i, is_last):
    """답변을 첫 마디 / 메뉴 카드(가로) / 마무리로 나눠 보여준다. 형식이 다르면 글로만 보여준다."""
    intro, menus, outro = ai.parse_reply(content)
    if not menus:
        st.write(content)
        return
    if intro:
        st.write(intro)
    # 항상 3칸으로 나눠 한 줄에 배치 → 메뉴 수와 상관없이 카드 크기가 같다 (남는 칸은 비움)
    # 설명 글 없이 메뉴명 + 버튼만
    cols = st.columns(3, gap="small")
    lock = eat_lock_left()
    eaten_ids = {row[0] for row in db.list_eaten()}  # 사이드바에서 지운 기록은 "기록했어요"도 풀린다
    for j, menu in enumerate(menus[:3]):
        with cols[j]:
            with st.container(border=True, key=f"card_{i}_{j}"):
                st.markdown(f"**{menu['emoji']} {menu['name']}**")
                # 모든 답변의 카드에 버튼 유지. 답변을 받는 중에는 누르면 답변이 끊기므로 잠시 막는다
                key = f"eat_{i}_{j}"
                # 하나를 고르면 EAT_LOCK_MINUTES분 동안 모든 카드의 선택을 막는다
                done = ss.eaten_now.get(key) in eaten_ids
                label = "✅ 기록했어요" if done else (f"⏳ {lock}분 뒤 가능" if lock else "이거 먹을게")
                st.button(label, key=key, disabled=done or bool(lock) or ss.pending,
                          on_click=eat, args=(menu["name"], key), width="stretch")
    if outro:
        st.write(outro)
    if is_last:
        st.button("🔄 다른 메뉴 추천", key=f"retry_{i}", on_click=retry)


if not history:
    # 첫 화면: 대화창 없이 가운데에 환영 문구 + 입력창. 입력하면 대화창이 떠오르며 나타난다 (chatIn 애니메이션)
    with st.container(key="hero"):
        st.markdown(f'<div class="hero-text">{ss.welcome}</div>', unsafe_allow_html=True)
        st.chat_input(PLACEHOLDER, key="hero_prompt", on_submit=submit, args=("hero_prompt",))
    st.stop()

chatbox = st.container(height=520, border=False, key="chatbox", autoscroll=True)
with chatbox:
    last_bot = max((i for i, m in enumerate(history) if m["role"] == "assistant"), default=-1)
    for i, msg in enumerate(history):
        if msg["role"] == "user":
            show_user(msg)
        else:
            with st.container(key=f"bmsg_{i}"), st.chat_message("assistant", avatar=BOT_AVATAR):
                show_reply(msg["content"], i, is_last=(i == last_bot and not ss.pending))
    if error := ss.pop("error", None):
        st.error(f"답변을 받지 못했어요: {error}")

# 답변을 기다리는 동안에는 입력창을 막는다
st.chat_input(
    "답변을 기다리는 중이에요..." if ss.pending else PLACEHOLDER,
    key="prompt",
    on_submit=submit,
    args=("prompt",),
    disabled=ss.pending,
)

if ss.pending:
    # 답변을 기다리는 동안 입력창의 전송(화살표) 버튼 자리에 취소 버튼을 겹쳐 보여준다
    st.bottom.button("취소", key="cancel", on_click=cancel)
    st.html("""<style>
    [data-testid="stBottomBlockContainer"] [data-testid="stVerticalBlock"] { position: relative; }
    [data-testid="stChatInputSubmitButton"] { visibility: hidden; }
    .st-key-cancel { position: absolute; top: 13px; right: 17px; z-index: 10; }
    .st-key-cancel button { min-height: 32px; height: 32px; padding: 0 12px; }
    </style>""")
    with chatbox, st.container(key="bmsg_pending"), st.chat_message("assistant", avatar=BOT_AVATAR):
        try:
            # 첫 글자가 도착할 때까지 "입력 중..."을 보여준다
            with st.spinner("입력 중..."):
                start, delay = time.time(), random.uniform(MIN_DELAY, MAX_DELAY)
                last = history[-1]
                if not last.get("auto"):
                    for food in ai.extract_dislikes(client, last["content"]):
                        if db.add_dislike(food):
                            ss.notices.append(f"'{food}'을(를) 못 먹는 음식에 저장했어요.")
                time.sleep(max(0, delay - (time.time() - start)))
                recommended = [
                    menu["name"]
                    for m in history if m["role"] == "assistant"
                    for menu in ai.parse_reply(m["content"])[1]
                ]
                chunks = ai.stream_reply(
                    client, history,
                    dislikes=[food for _, food in db.list_dislikes()],
                    recent=db.recent_eaten(),
                    recommended=recommended,
                )
                first = next(chunks, "")

            # 받는 동안에는 첫 마디만 실시간으로 보여주고, 메뉴 줄("- …")부터는 숨긴다.
            # 다 받으면 rerun되면서 카드로 한 번에 나타난다
            shown = st.empty()
            reply = ""
            for chunk in itertools.chain([first], chunks):
                reply += chunk
                shown.markdown(visible_part(reply))
            if reply:
                history.append({"role": "assistant", "content": reply})
            else:
                ss.error = "빈 답변이 왔어요. 다시 시도해 주세요."
        except ai.APITimeoutError:
            ss.error = f"응답이 {ai.TIMEOUT}초 넘게 없어서 중단했어요. 잠시 후 다시 시도해 주세요."
        except Exception as e:
            ss.error = str(e)
    ss.pending = False
    st.rerun()  # 입력창을 다시 열고 취소 버튼을 숨긴다
