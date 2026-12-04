import os
import re
import sys
import json
import datetime
import time
import traceback
from pathlib import Path
from src.generator import (
    generate_curriculum,
    generate_lesson_content,
    text_to_speech,
    generate_visuals,
    create_video,
    YOUR_NAME
)
from src.uploader import upload_to_youtube

CONTENT_PLAN_FILE = Path("content_plan.json")
OUTPUT_DIR = Path("output")
LESSONS_PER_RUN = 1
TEST_MODE = os.getenv("TEST_MODE", "true").lower() == "true"


def get_content_plan():
    if TEST_MODE:
        print("🧪 TEST MODE: Generating fresh Kannada Indian Automobile test topic...")
        return {
            "lessons": [
                {
                    "chapter": 1,
                    "part": 1,
                    "title": "ಭಾರತದ ಟಾಪ್ 5 ಮೈಲೇಜ್ ಕಾರುಗಳು 2026",
                    "status": "pending",
                    "youtube_id": None
                }
            ]
        }

    if not CONTENT_PLAN_FILE.exists():
        new_plan = generate_curriculum()
        with open(CONTENT_PLAN_FILE, 'w') as f:
            json.dump(new_plan, f, indent=2)
        return new_plan

    with open(CONTENT_PLAN_FILE, 'r') as f:
        return json.load(f)


def update_content_plan(plan):
    if not TEST_MODE:
        with open(CONTENT_PLAN_FILE, 'w') as f:
            json.dump(plan, f, indent=2)


def produce_lesson_videos(lesson):
    print(f"\n▶️ Starting production for: '{lesson['title']}'")
    chapter_safe = re.sub(r'[^\w]', '_', str(lesson['chapter'])).strip('_')
    part_safe = re.sub(r'[^\w]', '_', str(lesson['part'])).strip('_')
    unique_id = f"{datetime.datetime.now().strftime('%Y%m%d')}_{chapter_safe}_{part_safe}"

    lesson_content = generate_lesson_content(lesson['title'])

    intro_slide = {
        "title": lesson['title'],
        "content": f"{YOUR_NAME} ಕನ್ನಡ ಆಟೋಮೊಬೈಲ್ ಚಾನೆಲ್‌ಗೆ ಸ್ವಾಗತ",
        "image_query": "indian highway car driving"
    }
    outro_slide = {
        "title": "ಧನ್ಯವಾದಗಳು!",
        "content": "ಹೆಚ್ಚಿನ ಆಟೋಮೊಬೈಲ್ ಮಾಹಿತಿಗಾಗಿ ಲೈಕ್, ಶೇರ್ ಮತ್ತು ಸಬ್‌ಸ್ಕ್ರೈಬ್ ಮಾಡಿ!",
        "image_query": "modern car showroom"
    }
    all_slides = [intro_slide] + lesson_content['long_form_slides'] + [outro_slide]

    slide_scripts = [
        f"ನಮಸ್ಕಾರ, {YOUR_NAME} ಚಾನೆಲ್‌ಗೆ ಸ್ವಾಗತ. ಇಂದಿನ ವಿಷಯ: {lesson['title']}.",
        *[s['content'] for s in lesson_content['long_form_slides']],
        "ಈ ವಿಡಿಯೋ ಇಷ್ಟವಾದರೆ ಲೈಕ್ ಮಾಡಿ ಮತ್ತು ನಮ್ಮ ಚಾನೆಲ್‌ಗೆ ಸಬ್‌ಸ್ಕ್ರೈಬ್ ಆಗಿ. ಧನ್ಯವಾದಗಳು!"
    ]

    slide_audio_paths = []
    for i, script in enumerate(slide_scripts):
        audio_path = OUTPUT_DIR / f"audio_slide_{i+1}_{unique_id}.mp3"
        slide_audio_paths.append(text_to_speech(script, audio_path))

    slide_dir = OUTPUT_DIR / f"slides_long_{unique_id}"
    slide_paths = [
        generate_visuals(
            output_dir=slide_dir,
            video_type='long',
            slide_content=slide,
            slide_number=i + 1,
            total_slides=len(all_slides)
        )
        for i, slide in enumerate(all_slides)
    ]

    long_video_path = OUTPUT_DIR / f"long_video_{unique_id}.mp4"
    create_video(slide_paths, slide_audio_paths, long_video_path, 'long')

    long_thumb_path = generate_visuals(
        output_dir=OUTPUT_DIR,
        video_type='long',
        thumbnail_title=lesson['title']
    )

    short_script = f"{lesson_content['short_form_highlight']} ಪೂರ್ತಿ ವಿಡಿಯೋ ಲಿಂಕ್ ಡಿಸ್ಕ್ರಿಪ್ಷನ್‌ನಲ್ಲಿದೆ."
    short_audio_path = text_to_speech(short_script, OUTPUT_DIR / f"short_audio_{unique_id}.mp3")

    short_slide_dir = OUTPUT_DIR / f"slides_short_{unique_id}"
    short_slide_content = {
        "title": "ಕ್ವಿಕ್ ಆಟೋ ಟಿಪ್!",
        "content": lesson_content['short_form_highlight'],
        "image_query": "sports car india road"
    }
    short_slide_path = generate_visuals(
        output_dir=short_slide_dir,
        video_type='short',
        slide_content=short_slide_content,
        slide_number=1,
        total_slides=1
    )

    short_video_path = OUTPUT_DIR / f"short_video_{unique_id}.mp4"
    create_video([short_slide_path], [short_audio_path], short_video_path, 'short')

    if TEST_MODE:
        print(f"🧪 TEST MODE: Skipped YouTube upload. Videos saved to {OUTPUT_DIR}")
        return "TEST_MODE_OK"

    hashtags = lesson_content.get("hashtags", "#KannadaAuto #IndianCars #Automobile")
    long_desc = f"{lesson['title']}\n\n{hashtags}"
    long_video_id = upload_to_youtube(
        long_video_path,
        lesson['title'],
        long_desc,
        "Kannada,Indian Cars,Automobile,Auto News",
        long_thumb_path
    )
    return long_video_id


def main():
    print("🚀 Starting Kannada Automobile Video Generator")
    try:
        OUTPUT_DIR.mkdir(exist_ok=True)
        plan = get_content_plan()
        pending = [(i, lesson) for i, lesson in enumerate(plan['lessons']) if lesson['status'] == 'pending']

        for _, lesson in pending[:LESSONS_PER_RUN]:
            video_id = produce_lesson_videos(lesson)
            if video_id and not TEST_MODE:
                lesson['status'] = 'complete'
                lesson['youtube_id'] = video_id
            update_content_plan(plan)

    except Exception:
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
