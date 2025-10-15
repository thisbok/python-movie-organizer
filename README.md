# TMDB Fetcher - 영화 메타데이터 자동 정리 도구

TMDB API를 활용하여 영화 파일을 자동으로 정리하고 메타데이터를 저장하는 Python 스크립트입니다.

## 주요 기능

- 🌐 **TMDB API 연동**: 정확한 영화 정보 조회
- 🗂️ **3단계 폴더 구조**: 국가(국내/해외) → 장르 → 영화명
- 🎬 **파일명 자동 파싱**: 제목, 연도 추출 및 정확한 영화 매칭
- 📦 **메타데이터 저장**: INFO.json, poster.jpg, backdrop.jpg 자동 다운로드
- 🏷️ **자막 파일 지원**: .srt, .ass, .vtt 등 자동 인식 및 이동
- 🎯 **다양한 비디오 포맷**: mp4, mkv, avi, mov, wmv, flv 등 지원
- ⚡ **빠른 처리**: 파일 이동(rename) 방식으로 빠른 정리

## 폴더 구조

```
organized/
├── 국내/              # origin_country에 KR 포함
│   └── 코미디/
│       └── Korean_Movie/    # original_title 기준
│           ├── INFO.json
│           ├── poster.jpg
│           ├── backdrop.jpg
│           ├── Korean_Movie_[2020-'코미디'-7.2-12세].mp4
│           └── Korean_Movie.srt
└── 해외/              # origin_country에 KR 없음
    ├── 액션/
    │   └── Action_Film/
    │       ├── INFO.json
    │       ├── poster.jpg
    │       ├── backdrop.jpg
    │       └── Action_Film_[2019-'액션'-7.5-15세].mkv
    └── SF/
        └── SciFi_Movie/
            ├── INFO.json
            ├── poster.jpg
            ├── backdrop.jpg
            ├── SciFi_Movie_[2021-'SF'-6.8-15세].mkv
            └── SciFi_Movie.srt
```

## 설치

```bash
# 1. 필수 패키지 설치
pip install requests python-dotenv

# 2. .env 파일 생성 (프로젝트 루트)
TMDB_API_KEY=your_api_key_here
TMDB_BASE_URL=https://api.themoviedb.org/3
TMDB_IMAGE_BASE_URL=https://image.tmdb.org/t/p/original
```

### TMDB API 키 발급 (무료)

1. [TMDB 가입](https://www.themoviedb.org/signup)
2. [API 설정 페이지](https://www.themoviedb.org/settings/api) 접속
3. API Read Access Token 복사
4. `.env` 파일의 `TMDB_API_KEY`에 붙여넣기

## 사용법

```bash
# 디렉토리 전체 처리
python tmdb_fetcher.py "/path/to/movies"

# 단일 파일 처리
python tmdb_fetcher.py "MovieTitle.2020.1080p.mkv"

# 출력 경로 지정
python tmdb_fetcher.py "/path/to/movies" "/path/to/organized"
```

## 파일명 파싱 예시

다양한 형식의 파일명을 자동으로 인식합니다:

```
Movie.Title.2020.1080p.BluRay.mkv
→ 제목: "Movie Title" / 연도: 2020

Another.Film.2019.2160p.WEB-DL.mkv
→ 제목: "Another Film" / 연도: 2019

Sample Movie 2021.720p.mp4
→ 제목: "Sample Movie" / 연도: 2021

Film.Name.2018.mkv
→ 제목: "Film Name" / 연도: 2018
```

## 파일명 규칙

영상 파일은 다음 형식으로 이름이 변경됩니다:

```
{영화명}_[{연도}-'{장르}'-{평점}-{관람가}]{확장자}

예시:
Movie_Title_[2020-'액션'-7.5-15세].mkv
Sample_Film_[2019-'코미디'-6.8-12세].mp4
```

## 지원 파일 형식

### 비디오 파일
`.mp4`, `.mkv`, `.avi`, `.mov`, `.wmv`, `.flv`, `.m4v`, `.ts`, `.mpg`, `.mpeg`

### 자막 파일 (자동 인식)
`.srt`, `.ass`, `.ssa`, `.sub`, `.vtt`, `.idx`, `.smi`

## 처리 과정

1. **파일명 파싱**: 영화 제목과 연도 추출
2. **TMDB 검색**: 제목과 연도로 영화 검색 (API 1회)
3. **상세 정보**: 장르, 국가, 평점, 관람가 조회 (API 1회)
4. **폴더 생성**: `국가/장르/영화명/` 구조 생성
5. **파일 이동**: 영상 및 자막 파일 이동
6. **메타데이터**: INFO.json, poster.jpg, backdrop.jpg 저장

## 미디어 서버 호환성

생성된 이미지 파일명은 주요 미디어 서버와 호환됩니다:

| 파일명 | Plex | Kodi | Jellyfin | Emby |
|--------|------|------|----------|------|
| poster.jpg | ✅ | ✅ | ✅ | ✅ |
| backdrop.jpg | ✅ | ✅ | ✅ | ✅ |
| INFO.json | - | - | - | - |

## 요구사항

- Python 3.7+
- `requests` - TMDB API 통신
- `python-dotenv` - 환경 변수 관리

## 프로젝트 구조

```
python-kit/
├── tmdb_fetcher.py              # 메인 스크립트
├── .env                          # API 키 설정
├── requirements.txt              # 의존성
├── README.md                     # 문서
├── movie_detail_sample.json     # TMDB 응답 샘플
└── movie_search_sample.json     # TMDB 검색 샘플
```

## FAQ

### Q: 같은 영화를 여러 번 실행하면?

A: 파일이 이미 `organized/` 폴더에 있으면 다시 처리하지 않습니다.

### Q: 영화를 찾지 못하면?

A: "영화를 찾을 수 없습니다" 메시지 출력 후 다음 파일로 넘어갑니다. 파일명에 연도를 포함하면 정확도가 높아집니다.

### Q: 원본 파일은 어떻게 되나요?

A: 파일은 이동(rename)됩니다. 같은 드라이브면 즉시 이동, 다른 드라이브면 복사 후 원본 삭제됩니다.

### Q: 자막 파일은 자동으로 처리되나요?

A: 네. 영상 파일과 같은 이름의 자막 파일(.srt 등)을 자동으로 찾아 함께 이동합니다.

## 라이선스

MIT License

## 참고 링크

- [TMDb API 문서](https://developers.themoviedb.org/3)
- [TMDb API 키 발급](https://www.themoviedb.org/settings/api)

## 면책 조항

이 도구는 개인 소유의 합법적으로 취득한 미디어 파일을 정리하기 위한 목적으로만 사용해야 합니다. 저작권이 있는 콘텐츠의 불법 다운로드 또는 배포를 지원하거나 조장하지 않습니다.
