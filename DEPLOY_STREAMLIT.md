# Streamlit Cloud 배포 가이드

## 1) 배포 전 준비

필수 파일이 있어야 합니다.

- `app.py`
- `requirements.txt`

이미 준비되어 있습니다.

## 2) GitHub에 코드 올리기

```bash
cd "/Users/wsh/Desktop/단기투자 앱"
git init
git add .
git commit -m "streamlit app for short-term trading"
git branch -M main
git remote add origin <YOUR_GITHUB_REPO_URL>
git push -u origin main
```

## 3) Streamlit Community Cloud 배포

1. https://share.streamlit.io 접속
2. GitHub 연동
3. 배포할 저장소/브랜치 선택
4. Main file path: `app.py`
5. Deploy 클릭

배포 완료 후 고정 링크(`*.streamlit.app`)가 생성됩니다.

## 4) Secrets 설정 (텔레그램)

Cloud 대시보드의 App settings > Secrets에 아래 키를 등록:

```toml
TELEGRAM_BOT_TOKEN = "..."
TELEGRAM_CHAT_ID = "..."
```

앱은 `st.secrets`를 우선 읽고, 없으면 환경변수를 사용합니다.

## 5) 데이터(매매일지) 운영 주의

SQLite 파일은 클라우드 재시작 시 유지 보장이 약할 수 있습니다.
앱 내 `매매일지 > 백업/복원` 기능으로 주기적으로 CSV 백업하세요.

