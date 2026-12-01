# 프로그램 구조도

메뉴 고민 시간을 줄이기 위해, 상황을 입력하면 AI가 바로 메뉴를 정해주는 로컬 웹 챗봇(3초 메뉴 결정 챗봇)의 구성입니다.

## 1. 전체 구성

```mermaid
flowchart LR
    subgraph PC["내 PC (로컬)"]
        RUN["run.bat<br/>더블클릭 실행<br/>(Python 3.14)"]
        subgraph SERVER["Streamlit 서버 (localhost:8501)"]
            APP["app.py<br/>화면(UI)"]
            AI["ai.py<br/>AI 호출"]
            DBPY["db.py<br/>DB 읽기·쓰기"]
        end
        BROWSER["웹 브라우저<br/>채팅 화면"]
        DB[("menu.db<br/>SQLite<br/>(git 제외)")]
        ENV[".env<br/>API 키 · 모델 · 주소<br/>(git 제외)"]
        CONF[".streamlit/config.toml<br/>Deploy 버튼 숨김"]
        REQ["requirements.txt<br/>streamlit · openai · python-dotenv"]
    end

    subgraph CLOUD["외부 (인터넷)"]
        GW["mindlogic 게이트웨이<br/>OPENAI_BASE_URL"]
        GPT["gpt-5.4-nano"]
    end

    RUN -- "py -3.14 -m streamlit run app.py" --> APP
    REQ -. "pip install" .-> SERVER
    CONF -. "화면 설정" .-> APP
    ENV -. "load_dotenv()" .-> AI
    APP <-- "화면 표시 / 입력 전달" --> BROWSER
    APP -- "추천 요청 · 음식 확인" --> AI
    APP -- "저장 · 조회 · 삭제" --> DBPY
    DBPY <--> DB
    AI -- "시스템 프롬프트 + 대화 기록" --> GW
    GW --> GPT
    GPT -- "답변 (스트리밍)" --> GW
    GW -- "답변 (스트리밍)" --> AI
```

## 2. 파일별 내부 구성

```mermaid
flowchart TB
    subgraph APP["app.py (화면)"]
        direction TB
        A1["설정<br/>환영 문구 5개 · 입력 예시<br/>선택 잠금 10분 · 대기 0.8~1.5초"]
        A2["시작 처리<br/>API 키 확인 · DB 준비<br/>세션 상태 준비"]
        A3["화면 보조 (HTML/JS/CSS)<br/>자동 번역 차단 · 반응형 높이<br/>말풍선·카드 디자인 · 애니메이션"]
        A4["콜백<br/>submit · retry · cancel · new_chat<br/>add_dislike · eat"]
        A5["사이드바<br/>새 대화 · 못 먹는 음식 · 먹은 기록"]
        A6["첫 화면 / 대화 화면<br/>show_user · show_reply(카드)"]
        A7["답변 처리 (pending일 때)<br/>음식 추출 → 추천 호출<br/>→ 첫 마디만 실시간 표시"]
    end

    subgraph AIPY["ai.py (AI)"]
        direction TB
        B1["SYSTEM_PROMPT<br/>메뉴 고민을 줄여주는 친구<br/>'- 이모지 메뉴명: 이유' 형식"]
        B2["build_system_prompt<br/>시간대 · 못 먹는 음식<br/>최근 3일 먹은 메뉴 · 이미 추천한 메뉴"]
        B3["stream_reply<br/>최근 20개 메시지 · 스트리밍"]
        B4["extract_dislikes<br/>대화에서 못 먹는 음식 추출 (JSON)"]
        B5["check_food<br/>음식인지 확인 (JSON)"]
        B6["parse_reply<br/>답변 → 첫 마디 / 메뉴 / 마무리"]
        B7["make_client<br/>타임아웃 30초 · 재시도 2회"]
    end

    subgraph DBPY["db.py (DB)"]
        direction TB
        C1["init_db<br/>테이블 생성 · 30일 지난 기록 삭제"]
        C2["dislikes<br/>list · add(중복 방지) · remove"]
        C3["eaten<br/>list · add · remove<br/>recent_eaten(3일) · last_eaten_at"]
    end

    A2 --> C1
    A4 --> B5
    A4 --> C2
    A4 --> C3
    A5 --> C2
    A5 --> C3
    A6 --> B6
    A7 --> B4
    A7 --> B2
    B2 --> B3
    A7 --> B3
    A7 --> C2
    A7 --> C3
```

## 3. DB 구조 (menu.db)

```mermaid
erDiagram
    dislikes {
        INTEGER id PK
        TEXT food "UNIQUE, 못 먹는 음식"
        TEXT created_at "등록 시각"
    }
    eaten {
        INTEGER id PK
        TEXT menu "고른 메뉴"
        TEXT eaten_at "고른 시각"
    }
```

| 테이블 | 저장 경로 | 사용처 |
|---|---|---|
| `dislikes` | 사이드바 직접 추가(AI 음식 확인) / 대화 중 자동 추출 | 추천에서 항상 제외 |
| `eaten` | 메뉴 카드의 "이거 먹을게" | 최근 3일 메뉴 추천 제외 · 선택 후 10분 잠금 · 30일 보관 |

## 4. 데이터 저장 위치

| 데이터 | 저장 위치 | 새로고침 후 |
|---|---|---|
| 대화 기록 (`history`) | `st.session_state` | 사라짐 |
| 답변 대기 여부 (`pending`), 마지막 오류 (`error`) | `st.session_state` | 사라짐 |
| 환영 문구 (`welcome`), 알림 (`notices`) | `st.session_state` | 사라짐 |
| 이번 대화에서 고른 카드 (`eaten_now`: 카드 → 기록 id) | `st.session_state` | 사라짐 |
| 못 먹는 음식, 먹은 메뉴 기록 | `menu.db` | **유지** |

## 5. AI 호출 종류

| 호출 | 시점 | 보내는 것 | 받는 것 |
|---|---|---|---|
| 메뉴 추천 (`stream_reply`) | 메시지 전송 · 다른 메뉴 추천 | 시스템 프롬프트 + 참고 정보 + 최근 20개 메시지 | 답변 (스트리밍) |
| 못 먹는 음식 추출 (`extract_dislikes`) | 직접 입력한 메시지마다 | 사용자 메시지 | `{"dislikes": [...]}` |
| 음식 확인 (`check_food`) | 사이드바에서 음식 추가 | 입력한 글자 | `{"is_food": ..., "name": ...}` |

## 6. 화면 구성

```
[첫 화면]                                   [대화 화면]
┌──────────┬──────────────────────────┐    ┌──────────┬──────────────────────────────┐
│ 사이드바  │ 🍽️ 3초 메뉴 결정 챗봇      │    │ 사이드바  │ 🍽️ 3초 메뉴 결정 챗봇          │
│          │                          │    │          │ ╭────────── 대화창 (블러) ───╮ │
│ 🔄 새 대화│                          │    │ 🔄 새 대화│ │          ┌────────┐ 🙂  │ │
│          │   메뉴 고민 그만! …        │ →  │          │ │          │ 내 메시지│     │ │
│ 🚫 못 먹는│  ┌────────────────────┐  │    │ 🚫 못 먹는│ │          └────────┘     │ │
│   음식    │  │ 입력창          [↑] │  │    │   음식    │ │ 🍽️ 첫 마디              │ │
│          │  └────────────────────┘  │    │          │ │ [카드1] [카드2] [카드3]  │ │
│ 🍴 먹은   │                          │    │ 🍴 먹은   │ │ [🔄 다른 메뉴 추천]      │ │
│   메뉴 기록│                          │    │   메뉴 기록│ ╰─────────────────────────╯ │
│          │                          │    │          │ ┌ 입력창 ───────────── [↑] ┐ │
└──────────┴──────────────────────────┘    └──────────┴──────────────────────────────┘
```

- 첫 화면: 대화창 없이 환영 문구(5개 중 랜덤)와 입력창을 화면 세로 정중앙에 배치
- 첫 입력 후: 대화창이 아래에서 떠오르는 애니메이션과 함께 등장, 입력창은 하단으로 이동
- 높이: 화면 크기에 맞춰 자동 계산, 페이지 스크롤 없이 대화창 안에서만 스크롤
- 메뉴 카드: 항상 3칸 가로 배치, 고정 크기, 메뉴명 + "이거 먹을게" 버튼

## 7. 파일별 역할

| 파일 | 역할 | git |
|---|---|---|
| `app.py` | 화면, 대화 상태 관리, 콜백, 답변 처리 흐름 | 포함 |
| `ai.py` | 시스템 프롬프트, GPT 호출, 음식 추출·확인, 답변 분리 | 포함 |
| `db.py` | SQLite 테이블 생성, 저장·조회·삭제, 오래된 기록 정리 | 포함 |
| `run.bat` | 프로젝트 폴더로 이동 후 Python 3.14로 Streamlit 서버 실행 | 포함 |
| `.streamlit/config.toml` | Deploy 버튼 숨김, 사용 통계 전송 끔 | 포함 |
| `requirements.txt` | 필요한 패키지 목록 | 포함 |
| `README.md` | 프로젝트 소개와 주차별 기록 | 포함 |
| `docs/` | 구조도, 흐름도 | 포함 |
| `.env` | `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_BASE_URL` | 제외 |
| `menu.db` | 못 먹는 음식, 먹은 메뉴 기록 (개인 데이터) | 제외 |
| `PLAN.md` | 개발 계획 메모 | 제외 |

> 참고: 브라우저 자동 번역을 확실히 막기 위해 프로젝트 밖의 Streamlit 설치 파일(`streamlit/static/index.html`)의 언어 설정을 `lang="ko"`로 바꿔 두었습니다. Streamlit을 다시 설치하면 원래대로 돌아가며, 원본은 같은 폴더의 `index.html.bak`에 있습니다.
