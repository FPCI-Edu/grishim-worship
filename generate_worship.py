import os
import json
import time
import datetime
import urllib.request
import urllib.error
import firebase_admin
from firebase_admin import credentials, firestore

def get_available_models(api_key):
    list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
    with urllib.request.urlopen(list_url) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    excluded = ("tts", "image", "audio", "embedding", "aqa", "robotics")
    candidates = [
        m["name"] for m in data.get("models", [])
        if "generateContent" in m.get("supportedGenerationMethods", [])
        and not any(x in m["name"].lower() for x in excluded)
    ]
    # flash 모델 우선 정렬
    candidates.sort(key=lambda x: (0 if "flash" in x.lower() else 1, x))
    return candidates

def call_gemini(api_key, prompt):
    models = get_available_models(api_key)
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }).encode("utf-8")

    last_err = None
    for model_name in models:
        print("시도 중인 모델:", model_name)
        url = f"https://generativelanguage.googleapis.com/v1beta/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as resp:
                print("성공한 모델:", model_name)
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            print(f"모델 {model_name} 실패 (HTTP {e.code}), 다음 모델로 전환합니다.")
            last_err = e
            time.sleep(2)
            continue
    raise last_err

def main():
    kst = datetime.timezone(datetime.timedelta(hours=9))
    now = datetime.datetime.now(kst)
    today_str = now.strftime("%Y.%m.%d(월)")

    api_key = os.environ["GEMINI_API_KEY"]

    prompt = f"""
오늘은 {now.strftime('%Y년 %m월 %d일')}입니다.
한국 개신교 교회력(절기: 대림절, 성탄절, 주현절, 사순절, 부활절, 성령강림절, 맥추감사절, 추수감사절, 평신도주일 등)에 맞춰
인천제일교회 가정예배지 '제일ON예배'의 이번 주 내용을 JSON 형식으로만 출력해 주세요.

반드시 아래 JSON 키 구조를 정확히 지켜주세요 (마크다운 코드블록 없이 순수 JSON만 출력):
{{
  "season": "예: 대림절 3주차 · 자동 배포",
  "title": "이번 주 예배 주제 (짧고 따뜻하게)",
  "date": "{today_str} 발행",
  "scriptureTitle": "성경 본문 소제목",
  "scriptureText": "새한글성경 스타일의 쉽고 따뜻한 본문 말씀 1~3절",
  "scriptureRef": "예: 누가복음 2장 10-11절 (새한글성경)",
  "dramaTitle": "극 대본 제목",
  "dramaLines": [
    {{"role": "성경인물1", "text": "대사"}},
    {{"role": "성경인물2", "text": "대사"}}
  ],
  "missionTitle": "가정 생활미션 제목",
  "missionText": "이번 주 가족이 함께 실천할 구체적이고 따뜻한 생활미션 1~2문장",
  "prayerText": "가정이 함께 읽는 마무리 기도문 (2~3문장, '아멘.'으로 끝남)"
}}

조건:
1. dramaLines는 반드시 성경 내용 속 인물 3~4명으로 구성하고, 총 줄 수는 6~9줄(10줄 미만)으로 작성하세요. (현실 가족 역할 금지)
2. 전체 어조는 온 가족(어린이부터 부모까지)이 함께 읽기 쉽고 따뜻한 어조로 작성하세요.
"""

    result = call_gemini(api_key, prompt)
    raw_text = result["candidates"][0]["content"]["parts"][0]["text"].strip()
    worship_data = json.loads(raw_text)

    sa_info = json.loads(os.environ["FIREBASE_SERVICE_ACCOUNT"])
    cred = credentials.Certificate(sa_info)
    firebase_admin.initialize_app(cred)
    db = firestore.client()

    db.collection("worship").document("current").set(worship_data)
    print("이번 주 예배지 자동 업데이트 완료:", worship_data.get("title"))

if __name__ == "__main__":
    main()
