import re
import requests
import json
import os
import shutil
import stat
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
    반환: (한글제목, 영문제목, 연도, 대체제목리스트)
    """
    # 경로 구분자 제거 (폴더 경로가 포함된 경우 파일명만 추출)
    filename = os.path.basename(filename)

    # 연도 패턴 추출 (4자리 숫자)
    year_match = re.search(r'\b(19|20)\d{2}\b', filename)
    year = year_match.group(0) if year_match else None

    korean_title = None
    english_title = None
    alternative_titles = []  # @ 구분자로 나눈 대체 제목들

    # @ 구분자로 파싱
    if '@' in filename:
        # 확장자 제거
        temp_filename = re.sub(r'\.(mp4|mkv|avi|mov|wmv|flv)$', '', filename, flags=re.IGNORECASE)

        # @ 로 분리
        parts = temp_filename.split('@')

        for idx, part in enumerate(parts):
            # 점(.)만 공백으로 대체
            part = part.replace('.', ' ')
            # 중복 공백 제거
            cleaned_content = ' '.join(part.split()).strip()

            # 너무 짧으면 제외
            if len(cleaned_content) < 2:
                continue

            # 메타데이터 패턴 확인 (연도는 제외하고 나머지만 필터링)
            is_metadata = False
            if re.match(r'^\d{3,4}p', cleaned_content, re.IGNORECASE):  # 해상도
                is_metadata = True
            elif re.match(r'^(4K|BluRay|WEB|x26[45]|AAC|YTS)', cleaned_content, re.IGNORECASE):
                is_metadata = True

            if is_metadata:
                continue

            # 첫 번째 부분 - 주 제목
            if idx == 0:
                if re.search(r'[가-힣]', cleaned_content) and not korean_title:
                    korean_title = cleaned_content
                elif re.search(r'[A-Za-z]', cleaned_content) and not english_title:
                    english_title = cleaned_content
            else:
                # @ 뒤의 부분들 - 대체 제목으로 추가 (연도 제외)
                # 연도가 아니고 한글/영문이 포함된 경우만 대체 제목으로 추가
                if not re.match(r'^\d{4}$', cleaned_content):  # 연도가 아니면
                    if re.search(r'[가-힣A-Za-z]', cleaned_content):
                        if cleaned_content not in alternative_titles:
                            alternative_titles.append(cleaned_content)

        # @ 방식으로 제목을 찾았으면 리턴
        if korean_title or english_title:
            return korean_title, english_title, year, alternative_titles

    # @ 구분자가 없는 경우 기존 방식으로 추출
    if not korean_title and not english_title:
        # 제목 추출
        title = filename

        # 연도와 그 이후 모든 메타데이터 제거
        if year:
            # 연도를 기준으로 분리 (연도 앞의 모든 내용이 제목)
            parts = re.split(rf'[\s.,\\/-]+{year}', title)
            title = parts[0] if parts else title

        # 확장자 제거
        title = re.sub(r'\.(mp4|mkv|avi|mov|wmv|flv)$', '', title, flags=re.IGNORECASE)

        # 대괄호 제거
        title = re.sub(r'\[([^\]]+)\]', '', title)

        # 점(.)을 공백으로 대체
        title = title.replace('.', ' ')

        # 한글 제목과 영문 제목 분리
        title = title.strip()

        # 한글 제목 추출 (한글이 있는 경우)
        korean_match = re.search(r'[가-힣\s]+', title)
        korean_title = korean_match.group(0).strip() if korean_match else None
        if korean_title:
            korean_title = ' '.join(korean_title.split())  # 중복 공백 제거

        # 영문 제목 추출
        # 점이 이미 공백으로 변환되었으므로 공백으로 구분된 영어 단어들 찾기
        # 패턴 1: 공백으로 구분된 영어 단어들 (예: My Daughter is a Zombie)
        space_separated = re.search(r'[A-Z][a-zA-Z]+(?:\s+[A-Za-z][a-zA-Z]*)+', title)
        if space_separated:
            english_title = space_separated.group(0).strip()
        else:
            # 패턴 2: 단일 영어 단어 (1-2글자 대문자 포함, 예: IF, IT, US)
            single_word = re.search(r'\b[A-Z]{1,2}\b|\b[A-Z][a-z]+\b', title)
            if single_word:
                english_title = single_word.group(0)

    # 영문 제목 정리: 앞뒤 공백 제거 및 중복 공백 제거
    if english_title:
        english_title = ' '.join(english_title.split())
        # 연도가 포함되어 있으면 제거
        if year and year in english_title:
            english_title = english_title.replace(year, '').strip()

    return korean_title, english_title, year, alternative_titles

def search_movie(title, year=None, alternative_titles=None):
    """
    TMDB API로 영화 검색 (1번 요청)
    alternative_titles: @ 구분자로 나눈 추가 검색어 리스트
    """
    url = f"{TMDB_BASE_URL}/search/movie"
    headers = {
        "Authorization": f"Bearer {TMDB_API_KEY}"
    }
    params = {
        "query": title,
        "language": "ko-KR"
    }

    # year 파라미터는 TMDB API가 정확히 일치하는 것만 반환하므로 제거
    # 대신 결과에서 연도를 비교하여 가장 유사한 것을 선택
    print(f"검색 요청: {url}?query={quote(title)}&language=ko-KR")

    response = requests.get(url, headers=headers, params=params)

    if response.status_code == 200:
        data = response.json()
        results = data.get('results', [])

        if results:
            # 결과가 1개뿐이면 명확한 매치로 판단
            if len(results) == 1:
                print(f"유일한 검색 결과 선택: {results[0].get('title')} ({results[0].get('release_date', '')[:4] if results[0].get('release_date') else 'N/A'})")
                return results[0]

            # 1순위: 제목이 정확히 일치하는 결과 찾기
            for result in results:
                result_title = result.get('title', '').lower()
                result_original_title = result.get('original_title', '').lower()
                search_title_lower = title.lower()

                # 제목 또는 원제가 정확히 일치
                if result_title == search_title_lower or result_original_title == search_title_lower:
                    print(f"제목 정확 일치 결과 선택: {result.get('title')} (원제: {result.get('original_title')})")
                    return result

            # 2순위: 연도 정보가 있으면 가장 일치하는 결과 선택
            if year:
                best_match = None
                min_year_diff = float('inf')

                for result in results:
                    release_date = result.get('release_date', '')
                    if release_date:
                        result_year = release_date[:4]
                        try:
                            year_diff = abs(int(result_year) - int(year))
                            if year_diff < min_year_diff:
                                min_year_diff = year_diff
                                best_match = result
                        except ValueError:
                            continue

                # 연도 차이가 2년 이내면 최적 매치 반환
                if best_match and min_year_diff <= 2:
                    print(f"연도 일치 결과 발견 (차이: {min_year_diff}년): {best_match.get('title')} ({best_match.get('release_date', '')[:4]})")
                    return best_match
                elif best_match:
                    print(f"연도 차이가 큼 ({min_year_diff}년), 하지만 가장 근접한 결과 선택: {best_match.get('title')} ({best_match.get('release_date', '')[:4]})")
                    return best_match

            # 연도 정보가 없는 경우: 인기도(popularity)가 가장 높은 결과 선택
            if not year and len(results) > 1:
                best_match = max(results, key=lambda x: x.get('popularity', 0))
                print(f"연도 정보 없음 - 인기도 기준 최고 결과 선택: {best_match.get('title')} (인기도: {best_match.get('popularity', 0):.1f})")
                return best_match

            # 기본값: 첫 번째 결과 반환
            print(f"첫 번째 검색 결과 선택: {results[0].get('title')}")
            return results[0]

    # 첫 번째 검색 실패 시 alternative_titles로 순차 검색
    if alternative_titles:
        for alt_title in alternative_titles:
            if not alt_title or len(alt_title.strip()) < 2:
                continue

            print(f"대체 검색어로 재시도: {alt_title}")
            params["query"] = alt_title
            response = requests.get(url, headers=headers, params=params)

            if response.status_code == 200:
                data = response.json()
                results = data.get('results', [])

                if results:
                    # 결과가 1개뿐이면 명확한 매치
                    if len(results) == 1:
                        print(f"대체 검색어로 유일한 결과 발견: {results[0].get('title')} ({results[0].get('release_date', '')[:4] if results[0].get('release_date') else 'N/A'})")
                        return results[0]

                    # 1순위: 제목이 정확히 일치하는 결과 찾기
                    for result in results:
                        result_title = result.get('title', '').lower()
                        result_original_title = result.get('original_title', '').lower()
                        alt_title_lower = alt_title.lower()

                        # 제목 또는 원제가 정확히 일치
                        if result_title == alt_title_lower or result_original_title == alt_title_lower:
                            print(f"대체 검색어 - 제목 정확 일치 결과 선택: {result.get('title')} (원제: {result.get('original_title')})")
                            return result

                    # 2순위: 대체 검색에서도 연도 비교
                    if year:
                        best_match = None
                        min_year_diff = float('inf')

                        for result in results:
                            release_date = result.get('release_date', '')
                            if release_date:
                                result_year = release_date[:4]
                                try:
                                    year_diff = abs(int(result_year) - int(year))
                                    if year_diff < min_year_diff:
                                        min_year_diff = year_diff
                                        best_match = result
                                except ValueError:
                                    continue

                        if best_match and min_year_diff <= 2:
                            print(f"대체 검색어로 연도 일치 결과 발견: {best_match.get('title')} ({best_match.get('release_date', '')[:4]})")
                            return best_match
                        elif best_match:
                            print(f"대체 검색어로 근접한 연도 결과 선택: {best_match.get('title')} ({best_match.get('release_date', '')[:4]})")
                            return best_match

                    # 연도 정보 없으면 인기도 기준
                    if not year and len(results) > 1:
                        best_match = max(results, key=lambda x: x.get('popularity', 0))
                        print(f"대체 검색어 - 인기도 기준 선택: {best_match.get('title')} (인기도: {best_match.get('popularity', 0):.1f})")
                        return best_match

                    print(f"대체 검색어로 찾음: {results[0].get('title')}")
                    return results[0]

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
        "append_to_response": "credits,release_dates,belongs_to_collection"
    }

    print(f"상세 정보 요청: {url}?language=ko-KR&append_to_response=credits,release_dates,belongs_to_collection")

    response = requests.get(url, headers=headers, params=params)

    if response.status_code == 200:
        return response.json()

    return None

def detect_series(movie_details):
    """
    영화가 시리즈에 속하는지 감지
    반환: (시리즈명, 시리즈_한글명) 또는 (None, None)
    """
    # TMDB의 belongs_to_collection 정보 확인
    collection = movie_details.get('belongs_to_collection')

    if collection:
        collection_name = collection.get('name', '')
        # 한글 제목이 있는지 확인
        has_korean = bool(re.search(r'[가-힣]', collection_name))

        # 영문 원제 가져오기 (없으면 collection_name 사용)
        # TMDB API는 한글로 요청하면 한글 컬렉션명을 주므로, 원제는 별도로 없음
        # 그래서 컬렉션명을 그대로 사용
        print(f"시리즈 감지: {collection_name}")
        return collection_name, collection_name

    # 컬렉션 정보가 없으면 제목에서 시리즈 패턴 감지
    title = movie_details.get('title', '')
    original_title = movie_details.get('original_title', '')

    # 시리즈 패턴: "제목 숫자", "제목: 부제", "제목 Part 숫자" 등
    series_patterns = [
        r'^(.+?)\s+\d+$',  # "타이타닉 2"
        r'^(.+?)\s+[IVX]+$',  # "Rocky IV"
        r'^(.+?):\s*.+$',  # "해리포터: 마법사의 돌"
        r'^(.+?)\s+-\s+.+$',  # "미션 임파서블 - 폴아웃"
        r'^(.+?)\s+Part\s+\d+',  # "Part 1, Part 2"
        r'^(.+?)\s+Chapter\s+\d+',  # "Chapter 1"
    ]

    for pattern in series_patterns:
        match = re.match(pattern, title, re.IGNORECASE)
        if match:
            series_name = match.group(1).strip()
            print(f"제목에서 시리즈 패턴 감지: {series_name}")
            return series_name, series_name

        match = re.match(pattern, original_title, re.IGNORECASE)
        if match:
            series_name = match.group(1).strip()
            print(f"원제에서 시리즈 패턴 감지: {series_name}")
            return series_name, series_name

    return None, None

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

def safe_move_file(source, destination, source_drive=None, dest_drive=None):
    """
    파일을 안전하게 이동 (권한 문제 처리 포함)

    Args:
        source: 원본 파일 경로 (Path 객체)
        destination: 대상 파일 경로 (Path 객체)
        source_drive: 원본 드라이브 (캐싱용, 선택)
        dest_drive: 대상 드라이브 (캐싱용, 선택)

    Returns:
        성공 여부 (bool)
    """
    from pathlib import Path

    source = Path(source)
    destination = Path(destination)

    # 같은 드라이브인지 확인 (캐시된 값 사용 가능)
    if source_drive is None or dest_drive is None:
        try:
            source_drive = source.drive if source.drive else source.resolve().drive
            dest_drive = destination.parent.drive if destination.parent.drive else destination.resolve().parent.drive
        except:
            source_drive = None
            dest_drive = None

    same_drive = (source_drive == dest_drive and source_drive is not None)

    try:
        if same_drive:
            # 같은 드라이브: 빠른 rename 사용
            try:
                source.rename(destination)
                return True
            except PermissionError:
                # 권한 문제 발생 시에만 권한 변경 후 재시도
                try:
                    os.chmod(str(source), stat.S_IWRITE | stat.S_IREAD)
                    source.rename(destination)
                    return True
                except:
                    raise
        else:
            # 다른 드라이브: shutil.move 사용 (복사 후 삭제)
            shutil.move(str(source), str(destination))
            return True
    except PermissionError as pe:
        print(f"오류: 권한 문제로 파일을 이동할 수 없습니다 - {source}")
        print(f"상세: {pe}")
        return False
    except Exception as ex:
        print(f"오류: 파일 이동 실패 - {source}")
        print(f"상세: {ex}")
        return False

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

    # base_output_dir이 절대 경로가 아니면 파일이 있는 디렉토리 기준으로 생성
    base_output_path = Path(base_output_dir)
    if not base_output_path.is_absolute():
        base_output_path = file_path.parent / base_output_dir

    # organized 폴더 생성
    base_output_path.mkdir(parents=True, exist_ok=True)

    # 파일이 있는 폴더가 비어있는지 먼저 확인 (영상 파일이 이 파일 하나뿐인지)
    parent_folder = file_path.parent
    VIDEO_EXTENSIONS = {'.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.m4v', '.ts', '.mpg', '.mpeg'}

    video_files_in_folder = [f for f in parent_folder.glob('*') if f.is_file() and f.suffix.lower() in VIDEO_EXTENSIONS]

    # 영상 파일이 이 파일 하나뿐이고, 다른 파일도 없으면 빈폴더로 간주
    if len(video_files_in_folder) == 1 and video_files_in_folder[0] == file_path:
        # 다른 파일들 확인 (자막, 이미지, 텍스트 등)
        all_files_in_folder = [f for f in parent_folder.glob('*') if f.is_file()]

        # 영상 파일 외에 의미있는 파일이 없으면 (자막, zip 정도만 있으면) 빈폴더로 취급
        non_media_files = [f for f in all_files_in_folder
                          if f.suffix.lower() not in {'.srt', '.ass', '.ssa', '.sub', '.vtt', '.idx', '.smi', '.zip',
                                                       '.jpg', '.jpeg', '.png', '.gif', '.nfo', '.txt'}]

        if not non_media_files:
            print(f"\n파일: {file_path}")
            print("영상 파일이 하나뿐인 빈 폴더로 판단. 빈폴더로 이동합니다.")

            # 빈폴더로 이동
            parent_folder_name = parent_folder.name
            empty_folder_target = base_output_path / "빈폴더" / parent_folder_name

            counter = 1
            while empty_folder_target.exists():
                empty_folder_target = base_output_path / "빈폴더" / f"{parent_folder_name}_{counter}"
                counter += 1

            try:
                shutil.move(str(parent_folder), str(empty_folder_target))
                print(f"폴더 전체 이동: {empty_folder_target}")
                return True
            except Exception as e:
                print(f"폴더 이동 실패: {e}")
                # 실패하면 계속 진행
                pass

    # 파일명 파싱
    filename = file_path.name
    korean_title, english_title, year, alternative_titles = parse_filename(filename)
    print(f"\n파일: {file_path}")
    print(f"추출된 한글 제목: {korean_title}")
    print(f"추출된 영문 제목: {english_title}")
    print(f"추출된 연도: {year}")
    if alternative_titles:
        print(f"대체 제목: {alternative_titles}")

    # 1번 요청: 영화 검색 (한글 우선, 실패 시 영문, 최종적으로 대체 제목)
    search_result = None

    if korean_title:
        print(f"한글 제목으로 검색 중: {korean_title}")
        search_result = search_movie(korean_title, year, alternative_titles)

    if not search_result and english_title:
        print(f"영문 제목으로 검색 중: {english_title}")
        search_result = search_movie(english_title, year, alternative_titles)

    if not search_result:
        print("영화를 찾을 수 없습니다. 미분류 폴더로 이동합니다.")

        # 원본 파일의 상대 경로 구조 유지
        from pathlib import Path

        parent_folder = file_path.parent
        parent_folder_name = parent_folder.name

        # 파일이 루트 디렉토리에 있는지 확인 (organized의 부모 디렉토리와 같은지)
        is_root_file = (parent_folder == base_output_path.parent)

        if is_root_file:
            # 루트에 있는 파일: 파일명으로 폴더 생성하고 "미분류_" 추가
            folder_name = f"미분류_{file_path.stem}"  # 확장자 제외한 파일명
            new_folder_path = parent_folder / folder_name

            # 이름 충돌 시 번호 추가
            counter = 1
            while new_folder_path.exists():
                new_folder_path = parent_folder / f"미분류_{file_path.stem}_{counter}"
                counter += 1

            # 폴더 생성 및 파일 이동
            new_folder_path.mkdir(parents=True, exist_ok=True)
            new_file_path = new_folder_path / filename

            if not safe_move_file(file_path, new_file_path):
                return False

            # 관련 파일도 함께 이동
            RELATED_EXTENSIONS = {'.srt', '.ass', '.ssa', '.sub', '.vtt', '.idx', '.smi', '.zip'}
            file_stem = file_path.stem
            for related_ext in RELATED_EXTENSIONS:
                related_file = parent_folder / f"{file_stem}{related_ext}"
                if related_file.exists():
                    new_related_path = new_folder_path / f"{file_stem}{related_ext}"
                    safe_move_file(related_file, new_related_path)

            print(f"파일을 새 폴더로 이동: {new_folder_path}")
            return True
        else:
            # 폴더 안에 있는 파일: 폴더명 앞에 "미분류_" 추가
            new_folder_name = f"미분류_{parent_folder_name}"
            new_folder_path = parent_folder.parent / new_folder_name

            # 이름 충돌 시 번호 추가
            counter = 1
            while new_folder_path.exists():
                new_folder_path = parent_folder.parent / f"미분류_{parent_folder_name}_{counter}"
                counter += 1

            # 폴더명 변경 (이동 아님)
            try:
                parent_folder.rename(new_folder_path)
                print(f"폴더명 변경: {parent_folder} -> {new_folder_path}")
                return True
            except Exception as e:
                print(f"폴더명 변경 실패: {parent_folder} - {e}")
                return False

    movie_id = search_result['id']
    print(f"\n영화 발견: {search_result.get('title')} (ID: {movie_id})")

    # 2번 요청: 상세 정보 가져오기
    movie_details = get_movie_details(movie_id)

    if not movie_details:
        print("영화 상세 정보를 가져올 수 없습니다. 미분류 폴더로 이동합니다.")

        # 원본 파일의 상대 경로 구조 유지
        from pathlib import Path

        parent_folder = file_path.parent
        parent_folder_name = parent_folder.name

        # 파일이 루트 디렉토리에 있는지 확인
        is_root_file = (parent_folder == base_output_path.parent)

        if is_root_file:
            # 루트에 있는 파일: 파일명으로 폴더 생성하고 "미분류_" 추가
            folder_name = f"미분류_{file_path.stem}"  # 확장자 제외한 파일명
            new_folder_path = parent_folder / folder_name

            # 이름 충돌 시 번호 추가
            counter = 1
            while new_folder_path.exists():
                new_folder_path = parent_folder / f"미분류_{file_path.stem}_{counter}"
                counter += 1

            # 폴더 생성 및 파일 이동
            new_folder_path.mkdir(parents=True, exist_ok=True)
            new_file_path = new_folder_path / filename

            if not safe_move_file(file_path, new_file_path):
                return False

            # 관련 파일도 함께 이동
            RELATED_EXTENSIONS = {'.srt', '.ass', '.ssa', '.sub', '.vtt', '.idx', '.smi', '.zip'}
            file_stem = file_path.stem
            for related_ext in RELATED_EXTENSIONS:
                related_file = parent_folder / f"{file_stem}{related_ext}"
                if related_file.exists():
                    new_related_path = new_folder_path / f"{file_stem}{related_ext}"
                    safe_move_file(related_file, new_related_path)

            print(f"파일을 새 폴더로 이동: {new_folder_path}")
            return True
        else:
            # 폴더 안에 있는 파일: 폴더명 앞에 "미분류_" 추가
            new_folder_name = f"미분류_{parent_folder_name}"
            new_folder_path = parent_folder.parent / new_folder_name

            # 이름 충돌 시 번호 추가
            counter = 1
            while new_folder_path.exists():
                new_folder_path = parent_folder.parent / f"미분류_{parent_folder_name}_{counter}"
                counter += 1

            # 폴더명 변경 (이동 아님)
            try:
                parent_folder.rename(new_folder_path)
                print(f"폴더명 변경: {parent_folder} -> {new_folder_path}")
                return True
            except Exception as e:
                print(f"폴더명 변경 실패: {parent_folder} - {e}")
                return False

    # 시리즈 감지
    series_name, series_kr_name = detect_series(movie_details)

    # 장르 정보 가져오기
    genres = movie_details.get('genres', [])

    # 애니메이션인지 확인 (genres 배열에서 name이 '애니메이션'인 항목 검색)
    is_animation = any(genre.get('name') == '애니메이션' for genre in genres)

    # 폴더 장르 결정 (애니메이션 최우선, 그 외에는 첫 번째 장르)
    if is_animation:
        genre_folder = '애니메이션'
    elif genres:
        # 첫 번째 장르 사용
        genre_folder = genres[0].get('name', '미분류')
    else:
        genre_folder = '미분류'

    # 국내/해외 폴더 결정 (애니메이션은 국내/해외 구분 없음)
    if is_animation:
        country_folder = None
    else:
        country_folder = get_country_folder(movie_details)

    # original_title을 기준으로 영화명 폴더 생성
    original_title = movie_details.get('original_title', 'unknown')
    safe_title = re.sub(r'[<>:"/\\|?*\[\]]', '_', original_title)

    # 한국어 제목 확인 (title이 한글을 포함하면 사용)
    kr_title = movie_details.get('title', '')
    has_korean = bool(re.search(r'[가-힣]', kr_title))

    # 파일명에 사용할 제목 결정
    if has_korean and kr_title != original_title:
        # 한국어 제목이 있고 원제와 다르면 둘 다 사용
        safe_kr_title = re.sub(r'[<>:"/\\|?*\[\]]', '_', kr_title)
        display_title = f"{safe_kr_title} ({safe_title})"
        folder_title = display_title
    else:
        # 한국어 제목이 없거나 원제와 같으면 원제만 사용
        display_title = safe_title
        folder_title = safe_title

    # 출력 디렉토리 결정
    if is_animation:
        # 애니메이션: base_output_path/애니메이션/시리즈명(있으면)/영화명/
        if series_name:
            safe_series_name = re.sub(r'[<>:"/\\|?*\[\]]', '_', series_name)
            movie_folder = base_output_path / genre_folder / safe_series_name / folder_title
            print(f"애니메이션 시리즈 폴더 구조: {genre_folder}/{safe_series_name}/{folder_title}")
        else:
            movie_folder = base_output_path / genre_folder / folder_title
            print(f"애니메이션 폴더 구조: {genre_folder}/{folder_title}")
    else:
        # 일반 영화
        if series_name:
            # 시리즈인 경우: base_output_path/국내or해외/장르/시리즈명/영화명/
            safe_series_name = re.sub(r'[<>:"/\\|?*\[\]]', '_', series_name)
            movie_folder = base_output_path / country_folder / genre_folder / safe_series_name / folder_title
            print(f"시리즈 폴더 구조: {country_folder}/{genre_folder}/{safe_series_name}/{folder_title}")
        else:
            # 일반 영화: base_output_path/국내or해외/장르/영화명/
            movie_folder = base_output_path / country_folder / genre_folder / folder_title

    movie_folder.mkdir(parents=True, exist_ok=True)

    # 영상 파일명 생성: 영화명_[연도-'장르1, 장르2'-별점-관람가].확장자
    release_year = movie_details.get('release_date', '')[:4] or 'Unknown'  # YYYY
    vote_average = movie_details.get('vote_average', 0)
    rating = f"{vote_average:.1f}" if vote_average else "0.0"
    certification = get_kr_certification(movie_details)

    # 모든 장르를 쉼표로 연결
    all_genres = ', '.join([g.get('name', '') for g in genres if g.get('name')])
    if not all_genres:
        all_genres = '미분류'

    file_ext = file_path.suffix
    new_filename = f"{display_title}_[{release_year}-'{all_genres}'-{rating}-{certification}]{file_ext}"
    new_file_path = movie_folder / new_filename

    # 파일명 충돌 확인 및 처리
    if new_file_path.exists() and new_file_path != file_path:
        # 같은 파일명이 이미 존재하면 번호 추가
        counter = 1
        base_name = f"{display_title}_[{release_year}-'{all_genres}'-{rating}-{certification}]"
        while new_file_path.exists():
            new_filename = f"{base_name}_{counter}{file_ext}"
            new_file_path = movie_folder / new_filename
            counter += 1
        print(f"파일명 충돌 감지 - 번호 추가: {new_filename}")

    # 드라이브 정보 캐싱 (여러 파일 이동 시 재사용)
    source_drive = file_path.drive if file_path.drive else None
    dest_drive = new_file_path.parent.drive if new_file_path.parent.drive else None

    # 파일 이동
    if not safe_move_file(file_path, new_file_path, source_drive, dest_drive):
        return False

    # 자막 및 관련 파일 이동
    SUBTITLE_EXTENSIONS = {'.srt', '.ass', '.ssa', '.sub', '.vtt', '.idx', '.smi'}
    OTHER_EXTENSIONS = {'.zip'}

    # 같은 폴더 내의 모든 자막 파일 찾기 (파일명 매칭 방식이 아닌 확장자 기준)
    subtitle_files_found = []
    other_files_found = []

    for item in file_path.parent.iterdir():
        if item.is_file() and item != file_path:
            if item.suffix.lower() in SUBTITLE_EXTENSIONS:
                subtitle_files_found.append(item)
            elif item.suffix.lower() in OTHER_EXTENSIONS:
                other_files_found.append(item)

    # 자막 파일이 있을 때만 Subs 폴더 생성 및 이동
    if subtitle_files_found:
        subs_folder = movie_folder / "Subs"
        subs_folder.mkdir(parents=True, exist_ok=True)

        for subtitle_file in subtitle_files_found:
            # 원본 파일명 유지
            new_subtitle_path = subs_folder / subtitle_file.name
            safe_move_file(subtitle_file, new_subtitle_path, source_drive, dest_drive)

    # 기타 파일(zip 등)은 영화 폴더에 저장
    for other_file in other_files_found:
        new_other_path = movie_folder / f"{display_title}{other_file.suffix}"
        safe_move_file(other_file, new_other_path, source_drive, dest_drive)

    # INFO.JSON 저장 (원본 파일명 포함)
    movie_details['original_filename'] = filename
    json_filename = movie_folder / "INFO.json"
    with open(json_filename, 'w', encoding='utf-8') as f:
        json.dump(movie_details, f, ensure_ascii=False, indent=2)
    print(f"JSON 저장: {json_filename}")

    # 원본 파일명을 FILENAME.txt로 저장
    filename_txt = movie_folder / "FILENAME.txt"
    with open(filename_txt, 'w', encoding='utf-8') as f:
        f.write(filename)
    print(f"원본 파일명 저장: {filename_txt}")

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

    # 원본 폴더가 비어있으면 삭제
    original_parent_folder = file_path.parent
    try:
        # 폴더가 비어있는지 확인
        if original_parent_folder.exists() and original_parent_folder.is_dir():
            remaining_items = list(original_parent_folder.iterdir())
            if not remaining_items:
                original_parent_folder.rmdir()
                print(f"원본 빈 폴더 삭제: {original_parent_folder}")
    except Exception as e:
        print(f"원본 폴더 삭제 실패 (무시됨): {e}")

    # 완료 메시지
    if is_animation:
        if series_name:
            print(f"\n[완료] {genre_folder} > {safe_series_name} > {folder_title}")
        else:
            print(f"\n[완료] {genre_folder} > {folder_title}")
    else:
        if series_name:
            print(f"\n[완료] {country_folder} > {genre_folder} > {safe_series_name} > {folder_title}")
        else:
            print(f"\n[완료] {country_folder} > {genre_folder} > {folder_title}")
    return True

def check_and_move_empty_folder(folder_path, base_output_path):
    """
    영상 파일이 없는 폴더를 "빈폴더" 디렉토리로 이동

    Args:
        folder_path: 검사할 폴더 경로
        base_output_path: organized 디렉토리 경로

    Returns:
        이동 성공 여부 (bool)
    """
    from pathlib import Path

    VIDEO_EXTENSIONS = {'.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.m4v', '.ts', '.mpg', '.mpeg'}

    folder_path = Path(folder_path)

    # 폴더가 존재하지 않으면 리턴
    if not folder_path.exists() or not folder_path.is_dir():
        return False

    # organized 폴더 자체는 제외
    if folder_path == base_output_path or base_output_path in folder_path.parents:
        return False

    # 영상 파일이 있는지 확인
    try:
        # 폴더 내 모든 파일 검사 (하위 폴더 포함)
        has_video = False
        for item in folder_path.rglob('*'):
            if item.is_file() and item.suffix.lower() in VIDEO_EXTENSIONS:
                has_video = True
                break

        # 영상 파일이 없으면 빈폴더로 이동
        if not has_video:
            print(f"영상 파일 없는 폴더 발견: {folder_path}")

            # 빈폴더 목표 디렉토리 생성
            empty_folder_target = base_output_path / "빈폴더"
            empty_folder_target.mkdir(parents=True, exist_ok=True)

            # 폴더 이름 유지하여 이동
            folder_name = folder_path.name
            new_path = empty_folder_target / folder_name

            # 이름 충돌 시 번호 추가
            counter = 1
            while new_path.exists():
                new_path = empty_folder_target / f"{folder_name}_{counter}"
                counter += 1

            try:
                shutil.move(str(folder_path), str(new_path))
                print(f"빈 폴더 이동: {new_path}")
                return True
            except Exception as e:
                print(f"빈 폴더 이동 실패: {folder_path} - {e}")
                return False
    except PermissionError:
        return False

    return False

def organize_videos(source_dir, output_dir="organized"):
    """
    디렉토리 내의 모든 비디오 파일을 처리하여 장르별로 정리

    Args:
        source_dir: 비디오 파일이 있는 소스 디렉토리
        output_dir: 정리된 파일을 저장할 디렉토리
    """
    from pathlib import Path
    from datetime import datetime

    VIDEO_EXTENSIONS = {'.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.m4v', '.ts', '.mpg', '.mpeg'}

    source_path = Path(source_dir)
    if not source_path.exists():
        print(f"오류: 디렉토리를 찾을 수 없습니다 - {source_dir}")
        return

    # base_output_path 계산 (날짜-시간 추가)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base_output_path = Path(output_dir)
    if not base_output_path.is_absolute():
        output_dir_with_timestamp = f"{output_dir}_{timestamp}"
        base_output_path = source_path / output_dir_with_timestamp
    else:
        # 절대 경로인 경우 폴더명에 타임스탬프 추가
        base_output_path = Path(f"{output_dir}_{timestamp}")

    # 1단계: 빈 폴더 먼저 정리
    print("\n빈 폴더 검사 중...")
    print("="*60)

    # organized 폴더들을 제외한 모든 폴더 검사 (organized_로 시작하는 폴더 모두 제외)
    folders_to_check = sorted([f for f in source_path.rglob('*')
                              if f.is_dir()
                              and not f.name.startswith('organized')
                              and not any(p.name.startswith('organized') for p in f.parents)],
                             key=lambda p: len(p.parts), reverse=True)

    empty_folder_count = 0
    for folder in folders_to_check:
        if check_and_move_empty_folder(folder, base_output_path):
            empty_folder_count += 1

    if empty_folder_count > 0:
        print(f"빈 폴더 {empty_folder_count}개를 이동했습니다.")
    else:
        print("빈 폴더가 없습니다.")

    print("="*60)

    # 2단계: 모든 비디오 파일 찾기 (organized 폴더 제외)
    video_files = []
    for ext in VIDEO_EXTENSIONS:
        all_videos = source_path.rglob(f'*{ext}')
        # organized로 시작하는 폴더 내부는 제외
        filtered_videos = [v for v in all_videos
                          if not any(p.name.startswith('organized') for p in v.parents)
                          and not v.parent.name.startswith('organized')]
        video_files.extend(filtered_videos)

    if not video_files:
        print("비디오 파일을 찾을 수 없습니다.")
        return

    print(f"\n총 {len(video_files)}개의 비디오 파일을 찾았습니다.")
    print("="*60)

    success_count = 0
    fail_count = 0

    for video_file in video_files:
        try:
            # 절대 경로로 변환하여 전달
            if process_movie_file(video_file, str(base_output_path)):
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
