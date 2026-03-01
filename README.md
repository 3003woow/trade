# 단기 투자 운영 앱 V2 (개인 로컬용)

단기 투자 실무를 한 곳에서 관리하는 Streamlit 웹앱입니다.

## 주요 기능

- 종목 스크리닝(당일 조건 필터)
- 스크리닝 종목 뉴스/증권사 리포트 조회
- 매매일지 기록(SQLite 저장)
- 매매 결과 요약(손익, 승률, 보유기간, 월별 성과)
- 전략 백테스트(익절/손절/보유기간/수수료 반영)
- 자동평가 점수화(A~D)
- 텔레그램 알림 전송

## 1) 설치

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 2) 실행 (로컬/같은 Wi-Fi)

### 클릭 실행(권장)

`launch_app.command` 파일을 더블클릭하면 앱이 실행되고 브라우저가 자동으로 열립니다.

### 터미널 실행

```bash
./run_web.sh
```

또는:

```bash
python3 -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

## 3) 폰에서 접속

1. 노트북/PC에서 앱 실행
2. 폰을 같은 Wi-Fi에 연결
3. 폰 브라우저에서 `http://PC_IP:8501` 접속

## 4) 텔레그램 알림 설정(선택)

- 앱 화면 입력: Bot Token / Chat ID
- 환경변수: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
- Streamlit Cloud 사용 시: `App settings > Secrets` 등록 (`.streamlit/secrets.toml.example` 참고)

## 5) Streamlit Cloud 배포

- 배포 절차: `DEPLOY_STREAMLIT.md`
- 배포 후 `*.streamlit.app` 고정 링크 사용 가능
- 이 링크는 브라우저 주소 입력만으로 접속 가능

## 6) 데이터 백업

- `매매일지 > 백업/복원`에서 CSV 백업/복원 지원
- 클라우드 환경에서는 주기적 백업 권장

## 7) 데이터 출처

- 시세/시총/거래대금: `pykrx` (KRX)
- 뉴스/리포트: 네이버 금융 웹 페이지 스크래핑

## 8) 저장 위치

- 매매일지 DB: `data/trading_journal.db`
