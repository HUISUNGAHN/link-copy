# 링크 공유 (LinkShare)

YouTube 링크를 복사해 붙여넣으면 그 영상(또는 음성)을 받아 주는 Windows 프로그램.

- 링크 붙여넣기(Ctrl+V) → 영상 화질(2160~360p) 또는 음성 음질(MP3 48~22.05kHz, 앨범 아트 포함) 선택 → 다운로드
- 복사하면 바로 감지: YouTube에서 "공유 → 복사"를 누르면 알림이 뜨고, 누르면 옵션 창이 열림
- 단축키 **Ctrl+Alt+Y**: 어느 창에서든 복사한 링크로 옵션 창 열기
- 브라우저 북마크 버튼 **"링크 공유로 받기"**: YouTube 영상 화면에서 누르면 바로 옵션 창 (`linkshare://` 링크)
- 다운로드 리스트: 썸네일, 진행률·취소, 성공/실패와 시각, 다시 시도·실패 사유, 상태 필터, 선택 삭제, 새로고침(F5), 맨 위로 버튼
- 동시 4건, 창을 닫아도 트레이에서 계속 받기, Windows 시작 시 실행(선택), Wi-Fi·유선에서만 받기(선택)
- 앱 안 플레이어, 다른 앱에서 열기, 폴더에서 보기
- 다운로드 엔진 yt-dlp(nightly) 24시간마다 자동 업데이트, 설정에서 "지금 확인"
- 저장 위치: **다운로드** 폴더 (설정에서 영상·음성 폴더를 따로 바꿀 수 있음)

## 웹 페이지

**https://huisungahn.github.io/link-copy/** (같은 파일: `docs/index.html`, 내려받아 PC에서 열어도 됨)

1. YouTube 링크를 넣고 **받기** → 제목·썸네일 카드
2. 영상 화질 / 음성 음질 고르고 카드의 **받기**
3. 페이지가 PC의 링크 공유 앱에 **직접 연결**해 받기를 요청하고, 진행률·완료·실패를 페이지에서 보여 준다
   - 앱이 꺼져 있으면 `linkshare://open`으로 트레이에서 조용히 켠 뒤 연결
   - 처음 연결하는 페이지는 앱에 **"웹 페이지 연결"** 창이 뜬다 → **허용** (한 번만)
   - Chrome·Edge가 "로컬 네트워크의 기기에 액세스"를 물으면 허용
4. 받은 파일은 PC의 **다운로드** 폴더에 저장된다

브라우저만으로는 YouTube 영상을 직접 받을 수 없어서(브라우저 보안·YouTube 보호), 실제 받기는 PC 앱이 한다.

### 연결 방식 (앱 ↔ HTML)

- 앱이 `http://127.0.0.1:47321`(사용 중이면 47322, 47323)에 이 PC에서만 열리는 창구를 연다
- `GET /api/hello` 연결 확인 · `POST /api/pair` 허용 요청(앱 창에서 사용자가 허용하면 토큰) · `POST /api/download` `{url, type: video|audio, res, sr, title}` · `GET /api/items` 진행 상황 · `POST /api/retry`·`/api/cancel` `{id}` · `GET /api/file/<id>` 받은 파일
- 토큰 없이는 받기·목록을 거절하고, Host 헤더를 확인한다. 설정 → 웹 페이지 연결에서 끄거나 허용을 모두 해제할 수 있다

## 바로 받기 (만들어진 EXE)

**https://github.com/HUISUNGAHN/link-copy/releases/latest** 에서 `LinkShare-<버전>.zip`을 받아 압축을 풀고 `LinkShare\LinkShare.exe`를 실행한다.
(`main`에 올릴 때마다 GitHub Actions가 Windows에서 EXE를 만들어 Releases에 올린다.)

## 직접 만들기 (EXE 빌드)

1. 이 저장소를 받는다: 위쪽 초록색 **Code** 버튼 → **Download ZIP** → 압축 풀기
   (또는 `git clone https://github.com/HUISUNGAHN/link-copy.git`)
2. 압축을 푼 폴더에서 **`build-exe.bat`** 더블클릭 (Windows 10/11, 처음엔 10분쯤)
   - Python 3.12이 없으면 자동 설치(winget), yt-dlp·FFmpeg·Deno를 받아 EXE를 만든다
3. 끝나면 `dist\LinkShare\LinkShare.exe`가 생기고 바탕화면에 **"링크 공유"** 바로가기가 만들어진다
   - 다른 PC로 옮길 때는 `dist\LinkShare-<버전>.zip`을 복사해 압축을 풀고 `LinkShare.exe` 실행
4. 서명하지 않은 EXE라 처음 실행 때 "Windows의 PC 보호"가 뜨면 **추가 정보 → 실행**

빌드 옵션: `build-exe.bat -OneFile`(EXE 하나로, 시작이 조금 느림) · `-RefreshBin`(엔진 다시 받기) · `-NoShortcut`
문제가 생기면 `build\build-exe.log`를 확인한다.

## 쓰는 법

| 방법 | 하는 일 |
| --- | --- |
| 붙여넣기 | 창에서 Ctrl+V 또는 "링크 붙여넣기"/상단 + 버튼 |
| 복사 감지 | YouTube에서 링크 복사 → 알림 클릭 (창 위 "복사한 링크" 카드도 표시) |
| 단축키 | Ctrl+Alt+Y |
| 북마크 버튼 | 설정 → "브라우저 북마크 버튼" → 설치 → 빨간 버튼을 북마크바로 끌어다 놓기 |

리스트 조작: 완료 항목 클릭 = 재생, 오른쪽 클릭 = 메뉴, Ctrl+클릭 = 선택, Ctrl+A = 전체 선택, Delete = 삭제(파일은 남김), Esc = 선택 해제, F5 = 새로고침(파일이 지워진 완료 항목 정리), Home = 맨 위로.

## 데이터·레지스트리

- 앱 데이터: `%LOCALAPPDATA%\LinkShare` (`downloads.db`, `settings.json`, `thumbnails\`, `work\<id>\` 받는 중인 파일, `bin\yt-dlp.exe`)
- 레지스트리(현재 사용자만): `HKCU\Software\Classes\linkshare`(북마크 버튼 링크), `HKCU\...\CurrentVersion\Run\LinkShare`(시작 시 실행을 켰을 때)

## 개발

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-build.txt
python -m linkshare            # bin\ 또는 PATH에 yt-dlp가 있어야 다운로드됨
python -m pytest -q tests
```

```
linkshare/
├── app.py            시작·한 번만 실행(두 번째 실행은 링크만 넘김)·트레이·단축키·클립보드 감지
├── manager.py        다운로드 대기열 (동시 4건, 시작 간격 4초, 403 재시도, 봇 확인 후 3분 대기, 네트워크 설정)
├── options.py        옵션 → yt-dlp 인자, 진행률·오류 해석
├── urls.py           URL 추출, YouTube 영상 ID·썸네일
├── db.py             SQLite 다운로드 리스트
├── engine.py         yt-dlp·FFmpeg·Deno 위치, 버전·업데이트
├── proc.py           콘솔 창 없이 yt-dlp 실행
├── net.py            연결 종류 확인, 썸네일·미리보기 제목 (HTTPS만)
├── system.py         linkshare:// 등록·웹 페이지 옵션(type/res/sr) 해석
├── webapi.py         웹 페이지 연결 창구 (127.0.0.1, 허용 토큰), 북마크 설치 페이지, 시작 시 실행, Ctrl+Alt+Y
└── ui/               메인 창, 항목 카드, 옵션 창, 설정, 플레이어, 테마(밝은/어두운)
```

## 주의

개인 용도로만 사용하세요. 저작권과 YouTube 서비스 약관은 사용자가 지켜야 합니다.
함께 넣는 FFmpeg(GPL), yt-dlp(Unlicense), Deno(MIT)의 라이선스를 따릅니다.
