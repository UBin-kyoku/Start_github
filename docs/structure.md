# 프로그램 구조도

메뉴 고민 시간을 줄이기 위해, 상황을 입력하면 AI가 바로 메뉴를 정해주는 로컬 웹 챗봇(3초 메뉴 결정 챗봇)의 구성입니다.

```mermaid
flowchart LR
    subgraph PC["내 PC (로컬)"]
        RUN["run.bat<br/>더블클릭 실행"]
        subgraph SERVER["Streamlit 서버 (localhost:8501)"]
            APP["app.py"]
        end
        BROWSER["웹 브라우저<br/>채팅 화면"]
        ENV[".env<br/>API 키 · 모델 · 주소<br/>(git 제외)"]
        CONF[".streamlit/config.toml<br/>Deploy 버튼 숨김"]
        REQ["requirements.txt<br/>streamlit · openai · python-dotenv"]
    end

    subgraph CLOUD["외부 (인터넷)"]
        GW["mindlogic 게이트웨이<br/>OPENAI_BASE_URL"]
        GPT["gpt-5.4-nano"]
    end

    RUN -- "python -m streamlit run app.py" --> APP
    REQ -. "pip install" .-> APP
    CONF -. "화면 설정" .-> APP
    ENV -. "load_dotenv()" .-> APP
    APP <-- "화면 표시 / 입력 전달" --> BROWSER
    APP -- "시스템 프롬프트 + 대화 기록" --> GW
    GW --> GPT
    GPT -- "답변 스트리밍" --> GW
    GW -- "답변 스트리밍" --> APP
```

## app.py 내부 구성

```mermaid
flowchart TB
    subgraph APP["app.py"]
        direction TB
        CFG["설정<br/>MODEL · MIN/MAX_DELAY<br/>UNCLEAR_REPLY · SYSTEM_PROMPT"]
        KEY["API 키 확인<br/>없으면 안내 후 중단"]
        STATE["세션 상태 (st.session_state)<br/>history: 대화 기록<br/>pending: 답변 대기 중 여부<br/>error: 마지막 오류"]
        CB["콜백 함수<br/>submit(): 메시지 저장 · 대기 시작<br/>cancel(): 취소 표시 · 대기 해제"]
        UI["화면 그리기<br/>대화 목록 · 취소된 메시지 표시<br/>오류 표시 · 입력창"]
        WAIT["답변 처리 (pending일 때)<br/>취소 버튼 · 입력 중 표시<br/>API 호출 · 스트리밍 출력"]
    end

    CFG --> KEY --> STATE --> UI
    CB -- "상태 변경" --> STATE
    UI -- "입력 / 취소 클릭" --> CB
    STATE --> WAIT
    WAIT -- "답변 저장 · 오류 저장" --> STATE
```

## 파일별 역할

| 파일 | 역할 | git |
|---|---|---|
| `app.py` | 화면, 대화 상태 관리, AI 호출을 모두 담당 | 포함 |
| `run.bat` | 프로젝트 폴더로 이동 후 Streamlit 서버 실행 | 포함 |
| `.streamlit/config.toml` | Deploy 버튼 숨김, 사용 통계 전송 끔 | 포함 |
| `requirements.txt` | 필요한 패키지 목록 | 포함 |
| `README.md` | 프로젝트 소개와 주차별 기록 | 포함 |
| `.env` | `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_BASE_URL` | 제외 |
| `PLAN.md` | 개발 계획 메모 | 제외 |
