# AI: 시스템 프롬프트, GPT 호출, 싫어하는 음식 추출, 답변에서 추천 메뉴 분리
import json
import os
import re
from datetime import datetime

from dotenv import load_dotenv
from openai import APITimeoutError, OpenAI

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "gpt-5.4-nano")
TIMEOUT = 30  # 응답이 이 시간(초) 이상 없으면 중단
MAX_RETRIES = 2  # 네트워크 오류 시 자동 재시도 횟수
HISTORY_LIMIT = 20  # AI에게 보내는 최근 메시지 수

UNCLEAR_REPLY = "무슨 말인지 잘 이해하지 못했어요. 먹고 싶은 느낌이나 상황을 다시 입력해 주세요. (예: 가볍게, 혼밥)"
SYSTEM_PROMPT = f"""당신은 사용자의 메뉴 고민 시간을 줄여주는 친한 친구입니다. 목표는 사용자가 오래 고민하지 않고 바로 메뉴를 정하게 돕는 것입니다. 메신저로 대화하듯 자연스럽게 말하세요.

답변 구성 (매번 지키기)
1. 첫 마디: 사용자가 한 말을 짧게 받아서 반응하세요. 길게 공감하거나 해석하지 말고 바로 추천으로 넘어가세요.
   - 시간대, 혼밥/같이, 배달/외식, 예산, 날씨, 컨디션, 기분, 먹고 싶은 느낌 등 사용자가 준 정보는 무엇이든 추천 근거로 쓰세요.
2. 추천: 메뉴 1~3개와 각각의 추천 이유를 꼭 알려주세요.
   - 개수는 상황에 맞게 정하세요. 원하는 게 분명하면 1개, 보통은 2개, 막연할 때만 3개.
   - 메뉴마다 한 줄씩, 반드시 "- 이모지 메뉴명: 이유" 형식으로 쓰세요. (예: "- 🍲 돼지국밥: 든든하고 빨리 나와요.")
   - 메뉴명은 한 줄에 하나만 쓰세요. "A(또는 B)", "A/B"처럼 여러 메뉴를 묶지 마세요.
   - 이유는 30자 이내 한 문장으로, 사용자가 말한 상황과 연결해서 쓰세요.
3. 마무리(선택): 대부분은 추천으로 끝내세요. 정보가 부족해도 먼저 추천부터 하고, 꼭 필요할 때만 짧은 질문 하나를 덧붙이세요.
- 전체 답변은 짧게 유지하세요. 메신저 한 화면에 들어올 정도면 충분합니다.

대화 방식
- 이전 대화를 기억하고 이어서 말하세요. 사용자가 싫어하거나 못 먹는다고 한 음식은 계속 피하세요.
- 같은 문장 시작이나 표현을 매번 반복하지 마세요.
- 메뉴와 무관한 이야기에는 짧게 반응한 뒤 먹는 얘기로 이어가세요.
- 반드시 친근한 존댓말만 쓰세요(반말 금지). 이모지는 메뉴명 앞 1개만 쓰고, 그 밖의 이모지와 과장된 감탄은 쓰지 마세요.

답변 예시 (형식만 참고하고 문장은 그대로 따라 하지 마세요)
사용자: 혼밥인데 빨리 먹을 거
친구: 혼밥에 빨리라면 고민할 것 없이 이거요.
- 🍳 김치볶음밥: 금방 나오고 혼자 먹기 딱이에요.
- 🍜 잔치국수: 가볍게 후루룩 끝나요.

사용자: 우웅 아무거나
친구: 아무거나일 땐 실패 없는 걸로 바로 정해드릴게요.
- 🍲 돼지국밥: 든든하고 호불호가 적어요.

예외
- 입력이 자음·모음만 나열된 것("ㅃㅉㄸㄲ"), 키보드를 마구 친 것("asdf")처럼 전혀 뜻을 알 수 없으면 추측하지 말고 다음 문장만 그대로 답하세요: {UNCLEAR_REPLY}
- "우웅", "흠", "ㅠㅠ"처럼 감정이 담긴 짧은 말은 뜻을 알 수 없는 입력이 아닙니다. 대화로 받아주세요."""

EXTRACT_PROMPT = """사용자 메시지에서 사용자가 "못 먹는다", "싫어한다", "알레르기가 있다", "빼달라"고 직접 말한 음식·재료만 찾으세요.
- 그냥 언급만 했거나 먹고 싶다고 한 음식은 넣지 마세요.
- 음식 이름은 짧은 기본형으로 쓰세요. (예: "오이는 진짜 싫어" → "오이")
- 다른 말 없이 JSON만 답하세요: {"dislikes": ["음식1", "음식2"]}
- 없으면 {"dislikes": []}"""


FOOD_CHECK_PROMPT = """사용자가 "못 먹는 음식" 목록에 넣으려는 입력이 먹을 수 있는 음식·요리·식재료·음식 종류인지 판단하세요.
(예: 오이, 고수, 견과류, 해산물, 매운 음식, 마라탕 → 음식)
- 음식이면 짧은 기본형 이름으로: {"is_food": true, "name": "오이"}
- 음식이 아니면 (사람, 물건, 장소, 감정, 문장, 의미 없는 글자 등): {"is_food": false, "name": ""}
- 다른 말 없이 JSON만 답하세요."""


def _ask_json(client, system, text):
    """JSON으로만 답하게 한 짧은 호출. 답에서 {...} 부분을 꺼내 dict로 돌려준다."""
    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": text}],
    )
    raw = response.choices[0].message.content or ""
    found = re.search(r"\{.*\}", raw, re.S)
    return json.loads(found.group()) if found else {}


def check_food(client, text):
    """음식이면 정리된 이름, 아니면 None. API 오류는 호출한 쪽에서 처리하도록 그대로 올린다."""
    result = _ask_json(client, FOOD_CHECK_PROMPT, text)
    name = str(result.get("name") or "").strip()
    return name if result.get("is_food") is True and name else None


def make_client():
    return OpenAI(timeout=TIMEOUT, max_retries=MAX_RETRIES)


def time_slot(hour):
    if 5 <= hour <= 10:
        return "아침"
    if 11 <= hour <= 14:
        return "점심"
    if 15 <= hour <= 16:
        return "간식"
    if 17 <= hour <= 20:
        return "저녁"
    return "야식"


def build_system_prompt(dislikes, recent, recommended):
    now = datetime.now()
    lines = [
        f"- 현재 시각: {now:%H:%M} ({time_slot(now.hour)} 시간대). "
        "시간대에 어울리는 메뉴를 고르되, 사용자가 시간을 직접 말하면(예: 내일 점심) 그 말을 우선하세요.",
    ]
    if dislikes:
        lines.append(f"- 사용자가 못 먹거나 싫어하는 음식 (절대 추천 금지, 들어간 메뉴도 피하기): {', '.join(dislikes)}")
    if recent:
        lines.append(f"- 최근 3일 안에 먹은 메뉴 (추천 피하기): {', '.join(recent)}")
    if recommended:
        lines.append(f"- 이번 대화에서 이미 추천한 메뉴 (사용자가 다시 원하지 않는 한 피하기): {', '.join(recommended)}")
    return SYSTEM_PROMPT + "\n\n참고 정보\n" + "\n".join(lines)


def stream_reply(client, history, dislikes, recent, recommended):
    """답변 글자 조각을 차례로 내보내는 제너레이터. 취소한 메시지는 빼고 최근 HISTORY_LIMIT개만 보낸다."""
    convo = [{"role": m["role"], "content": m["content"]} for m in history if not m.get("cancelled")]
    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": build_system_prompt(dislikes, recent, recommended)}]
        + convo[-HISTORY_LIMIT:],
        stream=True,
    )
    return (c.choices[0].delta.content for c in response if c.choices and c.choices[0].delta.content)


def extract_dislikes(client, text):
    """사용자 메시지에서 못 먹는/싫어하는 음식을 뽑는다. 실패하면 빈 목록 (대화는 계속 진행)."""
    try:
        foods = _ask_json(client, EXTRACT_PROMPT, text).get("dislikes", [])
        return [f.strip() for f in foods if isinstance(f, str) and f.strip()]
    except Exception:
        return []


MENU_LINE = re.compile(r"^\s*[-*•]\s*(.+?)\s*[:：]\s*(.+?)\s*$")


def parse_reply(text):
    """답변을 (첫 마디, 메뉴 목록, 마무리)로 나눈다. 메뉴: {"emoji", "name", "reason"}.
    "- 이모지 메뉴명: 이유" 줄이 없으면 메뉴 목록이 비어 있고 전체가 첫 마디가 된다."""
    intro, menus, outro = [], [], []
    for line in text.splitlines():
        m = MENU_LINE.match(line)
        if m:
            label = m.group(1).replace("**", "").strip()
            first, _, rest = label.partition(" ")
            # 첫 단어에 글자·숫자가 없으면 이모지로 본다
            if rest and not re.search(r"\w", first):
                emoji, name = first, rest.strip()
            else:
                emoji, name = "🍽️", label
            menus.append({"emoji": emoji, "name": name, "reason": m.group(2).replace("**", "")})
        elif menus:
            outro.append(line)
        else:
            intro.append(line)
    return "\n".join(intro).strip(), menus, "\n".join(outro).strip()
