import re
import requests
import json
import os
from urllib.parse import quote
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# TMDB API Configuration
TMDB_API_KEY = os.getenv("TMDB_API_KEY")
TMDB_BASE_URL = os.getenv("TMDB_BASE_URL", "https://api.themoviedb.org/3")
TMDB_IMAGE_BASE_URL = os.getenv("TMDB_IMAGE_BASE_URL", "https://image.tmdb.org/t/p/original")

def parse_filename(filename):
    """
    파일명에서 제목과 연도 추출
    예: "좀비딸 My Daughter is a Zombie, 2025.1080p.WEBRip.H264.AAC.mp4"
    """
    # 경로 구분자 제거 (폴더 경로가 포함된 경우 파일명만 추출)
    filename = os.path.basename(filename)

    # 연도 패턴 추출 (4자리 숫자)
    year_match = re.search(r'\b(19|20)\d{2}\b', filename)
    year = year_match.group(0) if year_match else None

    # 제목 추출
    title = filename

    # 연도와 그 이후 모든 메타데이터 제거
    if year:
        # 연도를 기준으로 분리 (연도 앞의 모든 내용이 제목)
        parts = re.split(rf'[\s.,\\/-]+{year}', title)
        title = parts[0] if parts else title

    # 확장자 제거
    title = re.sub(r'\.(mp4|mkv|avi|mov|wmv|flv)$', '', title, flags=re.IGNORECASE)

    # 한글 제목과 영문 제목 분리
    title = title.strip()

    # 영문 제목 추출 시도
    # 패턴 1: 점으로 구분된 영어 단어들 (예: Bad.Boys.Ride.Or.Die)
    dot_separated = re.search(r'[A-Z][a-zA-Z]+(?:\.[A-Z][a-zA-Z]+)+', title)
    if dot_separated:
        english_title = dot_separated.group(0)
        # 점을 공백으로 변경
        query_title = english_title.replace('.', ' ')
    else:
        # 패턴 2: 공백으로 구분된 영어 단어들 (예: My Daughter is a Zombie)
        space_separated = re.search(r'[A-Z][a-zA-Z]+(?:\s+[A-Za-z][a-zA-Z]*)+', title)
        if space_separated:
            query_title = space_separated.group(0).strip()
        else:
            # 영문이 없으면 전체를 한글로 간주
            query_title = title

    return query_title.strip(), year

def search_movie(title, year=None):
    """
    TMDB API로 영화 검색 (1번 요청)
    """
    url = f"{TMDB_BASE_URL}/search/movie"
    headers = {
        "Authorization": f"Bearer {TMDB_API_KEY}"
    }
    params = {
        "query": title,
        "language": "ko-KR"
    }

    if year:
        params["year"] = year

    print(f"검색 요청: {url}?query={quote(title)}&year={year}&language=ko-KR")

    response = requests.get(url, headers=headers, params=params)

    if response.status_code == 200:
        data = response.json()
        if data.get('results') and len(data['results']) > 0:
            return data['results'][0]  # 첫 번째 결과 반환

    return None

def get_movie_details(movie_id):
    """
    영화 상세 정보 가져오기 (2번 요청)
    """
    url = f"{TMDB_BASE_URL}/movie/{movie_id}"
    headers = {
        "Authorization": f"Bearer {TMDB_API_KEY}"
    }
    params = {
        "language": "ko-KR",
        "append_to_response": "credits,release_dates"
    }

    print(f"상세 정보 요청: {url}?language=ko-KR&append_to_response=credits,release_dates")

    response = requests.get(url, headers=headers, params=params)

    if response.status_code == 200:
        return response.json()

    return None

def download_image(image_path, output_filename):
    """
    TMDB 이미지 다운로드
    """
    if not image_path:
        return False

    url = f"{TMDB_IMAGE_BASE_URL}{image_path}"

    try:
        response = requests.get(url)
        if response.status_code == 200:
            with open(output_filename, 'wb') as f:
                f.write(response.content)
            print(f"이미지 저장: {output_filename}")
            return True
    except Exception as e:
        print(f"이미지 다운로드 실패: {e}")

    return False

def get_country_folder(movie_details):
    """
    origin_country를 기반으로 국내/해외 폴더 결정
    """
    origin_countries = movie_details.get('origin_country', [])

    if not origin_countries:
        return '미분류'

    # KR이 포함되어 있으면 국내, 아니면 해외
    if 'KR' in origin_countries:
        return '국내'
    else:
        return '해외'

def get_genre_folder(movie_details):
    """
    영화 장르를 기반으로 폴더명 결정
    """
    genres = movie_details.get('genres', [])
    if genres:
        # 첫 번째 장르를 폴더명으로 사용
        return genres[0].get('name', '미분류')
    return '미분류'

def get_kr_certification(movie_details):
    """
    한국(KR) 시청 등급 추출
    """
    release_dates = movie_details.get('release_dates', {}).get('results', [])

    for country_data in release_dates:
        if country_data.get('iso_3166_1') == 'KR':
            dates = country_data.get('release_dates', [])
            if dates and dates[0].get('certification'):
                cert = dates[0].get('certification')
                return f"{cert}세" if cert.isdigit() else cert

    return 'NR'  # Not Rated

def process_movie_file(file_path, base_output_dir="organized"):
    """
    영화 파일을 처리하여 장르별 폴더로 이동하고 메타데이터 저장

    Args:
        file_path: 처리할 영화 파일 경로
        base_output_dir: 기본 출력 디렉토리 (기본값: "organized")

    Returns:
        처리 성공 여부
    """
    from pathlib import Path

    file_path = Path(file_path)

    # 파일이 존재하는지 확인
    if not file_path.exists():
        print(f"오류: 파일을 찾을 수 없습니다 - {file_path}")
        return False

    # 파일명 파싱
    filename = file_path.name
    title, year = parse_filename(filename)
    print(f"\n파일: {file_path}")
    print(f"추출된 제목: {title}")
    print(f"추출된 연도: {year}")

    # 1번 요청: 영화 검색
    search_result = search_movie(title, year)

    if not search_result:
        print("영화를 찾을 수 없습니다.")
        return False

    movie_id = search_result['id']
    print(f"\n영화 발견: {search_result.get('title')} (ID: {movie_id})")

    # 2번 요청: 상세 정보 가져오기
    movie_details = get_movie_details(movie_id)

    if not movie_details:
        print("영화 상세 정보를 가져올 수 없습니다.")
        return False

    # 국내/해외 폴더 결정
    country_folder = get_country_folder(movie_details)

    # 장르별 폴더 결정
    genre_folder = get_genre_folder(movie_details)

    # original_title을 기준으로 영화명 폴더 생성
    original_title = movie_details.get('original_title', 'unknown')
    safe_title = re.sub(r'[<>:"/\\|?*]', '_', original_title)

    # 출력 디렉토리: base_output_dir/국내or해외/장르/영화명/
    movie_folder = Path(base_output_dir) / country_folder / genre_folder / safe_title
    movie_folder.mkdir(parents=True, exist_ok=True)

    # 영상 파일명 생성: 영화명_[연도-'장르'-별점-관람가].확장자
    release_year = movie_details.get('release_date', '')[:4] or 'Unknown'  # YYYY
    vote_average = movie_details.get('vote_average', 0)
    rating = f"{vote_average:.1f}" if vote_average else "0.0"
    certification = get_kr_certification(movie_details)

    file_ext = file_path.suffix
    new_filename = f"{safe_title}_[{release_year}-'{genre_folder}'-{rating}-{certification}]{file_ext}"
    new_file_path = movie_folder / new_filename

    # 파일 이동 (같은 드라이브면 rename, 다른 드라이브면 move)
    try:
        # rename을 시도 (빠름)
        file_path.rename(new_file_path)
        print(f"파일 이동: {new_file_path}")
    except OSError:
        # 다른 드라이브거나 권한 문제시 shutil.move 사용
        import shutil
        shutil.move(str(file_path), str(new_file_path))
        print(f"파일 이동 (복사 후 삭제): {new_file_path}")

    # 자막 파일 이동 (.srt, .ass, .ssa, .sub, .vtt 등)
    SUBTITLE_EXTENSIONS = {'.srt', '.ass', '.ssa', '.sub', '.vtt', '.idx', '.smi'}
    file_stem = file_path.stem  # 확장자 제외한 파일명

    # 같은 디렉토리에서 같은 이름의 자막 파일 찾기
    for subtitle_ext in SUBTITLE_EXTENSIONS:
        subtitle_file = file_path.parent / f"{file_stem}{subtitle_ext}"
        if subtitle_file.exists():
            new_subtitle_path = movie_folder / f"{safe_title}{subtitle_ext}"
            try:
                subtitle_file.rename(new_subtitle_path)
                print(f"자막 파일 이동: {new_subtitle_path}")
            except OSError:
                import shutil
                shutil.move(str(subtitle_file), str(new_subtitle_path))
                print(f"자막 파일 이동 (복사 후 삭제): {new_subtitle_path}")

    # INFO.JSON 저장
    json_filename = movie_folder / "INFO.json"
    with open(json_filename, 'w', encoding='utf-8') as f:
        json.dump(movie_details, f, ensure_ascii=False, indent=2)
    print(f"JSON 저장: {json_filename}")

    # 이미지 다운로드
    poster_path = movie_details.get('poster_path')
    backdrop_path = movie_details.get('backdrop_path')

    if poster_path:
        poster_ext = os.path.splitext(poster_path)[1]
        poster_filename = movie_folder / f"POSTER{poster_ext}"
        download_image(poster_path, str(poster_filename))

    if backdrop_path:
        backdrop_ext = os.path.splitext(backdrop_path)[1]
        backdrop_filename = movie_folder / f"BACKDROP{backdrop_ext}"
        download_image(backdrop_path, str(backdrop_filename))

    print(f"\n[완료] {country_folder} > {genre_folder} > {safe_title}")
    return True

def organize_videos(source_dir, output_dir="organized"):
    """
    디렉토리 내의 모든 비디오 파일을 처리하여 장르별로 정리

    Args:
        source_dir: 비디오 파일이 있는 소스 디렉토리
        output_dir: 정리된 파일을 저장할 디렉토리
    """
    from pathlib import Path

    VIDEO_EXTENSIONS = {'.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.m4v', '.ts', '.mpg', '.mpeg'}

    source_path = Path(source_dir)
    if not source_path.exists():
        print(f"오류: 디렉토리를 찾을 수 없습니다 - {source_dir}")
        return

    # 모든 비디오 파일 찾기
    video_files = []
    for ext in VIDEO_EXTENSIONS:
        video_files.extend(source_path.rglob(f'*{ext}'))

    if not video_files:
        print("비디오 파일을 찾을 수 없습니다.")
        return

    print(f"\n총 {len(video_files)}개의 비디오 파일을 찾았습니다.")
    print("="*60)

    success_count = 0
    fail_count = 0

    for video_file in video_files:
        try:
            if process_movie_file(video_file, output_dir):
                success_count += 1
            else:
                fail_count += 1
        except Exception as e:
            print(f"오류 발생: {video_file.name} - {e}")
            fail_count += 1

        print("="*60)

    print(f"\n처리 완료!")
    print(f"성공: {success_count}개")
    print(f"실패: {fail_count}개")

if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        # 명령행 인자로 디렉토리 또는 파일 경로 받기
        target = sys.argv[1]
        output_dir = sys.argv[2] if len(sys.argv) > 2 else "organized"

        from pathlib import Path
        target_path = Path(target)

        if target_path.is_file():
            # 단일 파일 처리
            process_movie_file(target_path, output_dir)
        elif target_path.is_dir():
            # 디렉토리 전체 처리
            organize_videos(target, output_dir)
        else:
            print(f"오류: {target}은(는) 유효한 파일 또는 디렉토리가 아닙니다.")
    else:
        # 예시 실행
        print("사용법: python tmdb_fetcher.py <파일 또는 디렉토리> [출력 디렉토리]")
        print("\n예시 실행...")
        test_filename = "좀비딸 My Daughter is a Zombie, 2025.1080p.WEBRip.H264.AAC.mp4"
        process_movie_file(test_filename, "organized")
