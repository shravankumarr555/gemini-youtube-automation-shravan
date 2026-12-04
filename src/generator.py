# FILE: src/generator.py (Kannada + Indian Automobiles Test Version)

import os
import json
import time
import random
import requests
from io import BytesIO
from google import genai
from gtts import gTTS
from gtts.tts import gTTSError
from moviepy.editor import AudioFileClip, ImageClip, CompositeAudioClip, concatenate_videoclips, vfx
from moviepy.config import change_settings
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from pathlib import Path
from pydub import AudioSegment

ASSETS_PATH = Path("assets")
KANNADA_FONT = ASSETS_PATH / "fonts/kannada.ttf"
FONT_FILE = KANNADA_FONT if KANNADA_FONT.exists() else (ASSETS_PATH / "fonts/arial.ttf")
BACKGROUND_MUSIC_PATH = ASSETS_PATH / "music/bg_music.mp3"
FALLBACK_THUMBNAIL_FONT = ImageFont.load_default()
YOUR_NAME = "Auto Kannada"

TTS_MAX_ATTEMPTS = 5
TTS_BACKOFF_SECONDS = 5
TTS_MIN_GAP_SECONDS = 2
_last_tts_request = 0.0

if os.name == 'posix':
    change_settings({"IMAGEMAGICK_BINARY": "/usr/bin/convert"})


def get_stock_image(query, video_type):
    """Searches for a relevant automobile image on Pixabay or Pexels."""
    pixabay_key = os.getenv("PIXABAY_API_KEY")
    pexels_api_key = os.getenv("PEXELS_API_KEY")

    if pixabay_key:
        orientation = 'horizontal' if video_type == 'long' else 'vertical'
        try:
            params = {
                "key": pixabay_key,
                "q": query,
                "image_type": "photo",
                "orientation": orientation,
                "per_page": 3,
                "safesearch": "true",
            }
            response = requests.get("https://pixabay.com/api/", params=params, timeout=15)
            response.raise_for_status()
            data = response.json()
            if data.get("hits"):
                image_url = data["hits"][0]["largeImageURL"]
                image_response = requests.get(image_url, timeout=15)
                image_response.raise_for_status()
                return Image.open(BytesIO(image_response.content)).convert("RGBA")
        except Exception as e:
            print(f"⚠️ Pixabay fetch warning for '{query}': {e}")

    if pexels_api_key:
        orientation = 'landscape' if video_type == 'long' else 'portrait'
        try:
            headers = {"Authorization": pexels_api_key}
            params = {"query": query, "per_page": 1, "orientation": orientation}
            response = requests.get("https://api.pexels.com/v1/search", headers=headers, params=params, timeout=15)
            response.raise_for_status()
            data = response.json()
            if data.get('photos'):
                image_url = data['photos'][0]['src']['large2x']
                image_response = requests.get(image_url, timeout=15)
                image_response.raise_for_status()
                return Image.open(BytesIO(image_response.content)).convert("RGBA")
        except Exception as e:
            print(f"⚠️ Pexels fetch warning for '{query}': {e}")

    print("⚠️ No stock image fetched. Using solid color background.")
    return None


def _throttle_tts():
    global _last_tts_request
    elapsed = time.monotonic() - _last_tts_request
    if elapsed < TTS_MIN_GAP_SECONDS:
        time.sleep(TTS_MIN_GAP_SECONDS - elapsed)
    _last_tts_request = time.monotonic()


def text_to_speech(text, output_path):
    """Converts Kannada script to speech using gTTS."""
    print("🎤 Converting Kannada script to speech...")
    temp_mp3_path = str(output_path).replace('.mp3', '_temp.mp3')
    wav_path = str(output_path.with_suffix('.wav'))

    for attempt in range(1, TTS_MAX_ATTEMPTS + 1):
        try:
            _throttle_tts()
            tts = gTTS(text=text, lang='kn', slow=False)
            tts.save(temp_mp3_path)

            if os.path.getsize(temp_mp3_path) < 1024:
                raise gTTSError("gTTS wrote an empty or truncated audio file.")

            audio = AudioSegment.from_mp3(temp_mp3_path)
            audio.export(wav_path, format="wav", codec="pcm_s16le")
            os.remove(temp_mp3_path)
            return Path(wav_path)
        except Exception as e:
            if os.path.exists(temp_mp3_path):
                os.remove(temp_mp3_path)
            if attempt == TTS_MAX_ATTEMPTS:
                raise
            delay = TTS_BACKOFF_SECONDS * (2 ** (attempt - 1)) + random.uniform(0, 2)
            time.sleep(delay)


def generate_curriculum(previous_titles=None):
    """Generates an Indian Automobile topic plan in Kannada."""
    print("🤖 Generating Indian Automobile content plan in Kannada...")
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    history = ""
    if previous_titles:
        formatted = "\n".join([f"{i+1}. {t}" for i, t in enumerate(previous_titles)])
        history = f"Already covered:\n{formatted}\nGenerate fresh topics.\n"

    prompt = f"""
    You are an Indian automobile YouTube creator for a Kannada channel called '{YOUR_NAME}'.
    {history}
    Generate 10 engaging YouTube video topics about Indian automobiles (cars, SUVs, EVs, bikes, mileage tips, safety ratings, Tata, Mahindra, Maruti Suzuki, Hyundai, Royal Enfield, Ola/Ather).
    Write every "title" in natural conversational Kannada script (keeping brand/model names or terms like EV, SUV, kmpl clear).

    Respond with ONLY a valid JSON object containing a key "lessons" which is a list of 10 objects.
    Each object must have keys: "chapter" (1), "part" (1 to 10), "title" (in Kannada), "status" ("pending"), and "youtube_id" (null).
    """
    response = client.models.generate_content(model='gemini-3.5-flash-lite', contents=prompt)
    json_string = response.text.strip().replace("```json", "").replace("```", "")
    return json.loads(json_string)


def generate_lesson_content(lesson_title):
    """Generates Kannada slides, script, and English image search queries."""
    print(f"🤖 Generating Kannada content for: '{lesson_title}'...")
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    prompt = f"""
    You are creating a video for the Kannada Indian Automobile YouTube channel '{YOUR_NAME}'.
    Topic: '{lesson_title}'.

    Write in natural, engaging spoken Kannada (ಕನ್ನಡ) suitable for car and bike enthusiasts in Karnataka.
    Keep common terms like EV, SUV, kmpl, price, mileage simple and clear.

    Return ONLY valid JSON with three keys:
    1. "long_form_slides": A list of 5 to 6 slide objects. Each object must have:
       - "title": Short slide heading in Kannada.
       - "content": 2 to 3 natural spoken sentences in Kannada for narration and slide display.
       - "image_query": A short 2-4 word English search query for stock photos (e.g., "modern suv road", "electric car charging", "motorcycle highway").
    2. "short_form_highlight": A punchy 1-2 sentence Kannada summary for a YouTube Short.
    3. "hashtags": 5 space-separated hashtags (mix of English and Kannada auto tags).
    """
    response = client.models.generate_content(model='gemini-3.5-flash-lite', contents=prompt)
    json_string = response.text.strip().replace("```json", "").replace("```", "")
    return json.loads(json_string)


def generate_visuals(output_dir, video_type, slide_content=None, thumbnail_title=None, slide_number=0, total_slides=0):
    output_dir.mkdir(exist_ok=True, parents=True)
    is_thumbnail = thumbnail_title is not None

    width, height = (1920, 1080) if video_type == 'long' else (1080, 1920)
    title = thumbnail_title if is_thumbnail else slide_content.get("title", "")
    search_query = "indian car highway" if is_thumbnail else (slide_content.get("image_query") or "modern car")
    bg_image = get_stock_image(search_query, video_type)

    if not bg_image:
        bg_image = Image.new('RGBA', (width, height), color=(12, 17, 29))
    bg_image = bg_image.resize((width, height)).filter(ImageFilter.GaussianBlur(5))
    darken_layer = Image.new('RGBA', bg_image.size, (0, 0, 0, 150))
    final_bg = Image.alpha_composite(bg_image, darken_layer).convert("RGB")

    if is_thumbnail and video_type == 'long':
        w, h = final_bg.size
        if h > w:
            final_bg = final_bg.transpose(Image.ROTATE_270).resize((1920, 1080))

    draw = ImageDraw.Draw(final_bg)

    try:
        title_font = ImageFont.truetype(str(FONT_FILE), 72 if video_type == 'long' else 82)
        content_font = ImageFont.truetype(str(FONT_FILE), 42 if video_type == 'long' else 50)
        footer_font = ImageFont.truetype(str(FONT_FILE), 25 if video_type == 'long' else 32)
    except IOError:
        title_font = content_font = footer_font = FALLBACK_THUMBNAIL_FONT

    if not is_thumbnail:
        header_height = int(height * 0.18)
        draw.rectangle([0, 0, width, header_height], fill=(25, 40, 65, 200))

        words = title.split()
        title_lines = []
        current_line = ""
        for word in words:
            test_line = f"{current_line} {word}".strip()
            bbox = draw.textbbox((0, 0), test_line, font=title_font)
            if bbox[2] - bbox[0] < width * 0.9:
                current_line = test_line
            else:
                title_lines.append(current_line)
                current_line = word
        title_lines.append(current_line)

        line_height = title_font.getbbox("A")[3] + 15
        y_text = (header_height - len(title_lines) * line_height) / 2

        for line in title_lines:
            bbox = draw.textbbox((0, 0), line, font=title_font)
            x = (width - (bbox[2] - bbox[0])) / 2
            draw.text((x, y_text), line, font=title_font, fill=(255, 255, 255))
            y_text += line_height

        content = slide_content.get("content", "")
        words = content.split()
        lines = []
        current_line = ""
        for word in words:
            test_line = f"{current_line} {word}".strip()
            if draw.textbbox((0, 0), test_line, font=content_font)[2] < width * 0.85:
                current_line = test_line
            else:
                lines.append(current_line)
                current_line = word
        lines.append(current_line)

        line_height = content_font.getbbox("A")[3] + 20
        total_text_height = len(lines) * line_height
        y_text = (height - total_text_height) / 2 if len(content.split()) < 10 else header_height + 100

        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=content_font)
            x = (width - (bbox[2] - bbox[0])) / 2
            draw.text((x, y_text), line, font=content_font, fill=(230, 230, 230))
            y_text += line_height

        footer_height = int(height * 0.06)
        draw.rectangle([0, height - footer_height, width, height], fill=(25, 40, 65, 200))
        draw.text((40, height - footer_height + 12), YOUR_NAME, font=footer_font, fill=(180, 180, 180))

        if total_slides > 0:
            slide_num_text = f"Slide {slide_number} / {total_slides}"
            bbox = draw.textbbox((0, 0), slide_num_text, font=footer_font)
            draw.text((width - bbox[2] - 40, height - footer_height + 12), slide_num_text, font=footer_font, fill=(180, 180, 180))
    else:
        bbox = draw.textbbox((0, 0), title, font=title_font)
        x = (width - (bbox[2] - bbox[0])) / 2
        y = (height - (bbox[3] - bbox[1])) / 2
        draw.text((x, y), title, font=title_font, fill=(255, 255, 255), stroke_width=2, stroke_fill="black")

    file_prefix = "thumbnail" if is_thumbnail else f"slide_{slide_number:02d}"
    path = output_dir / f"{file_prefix}.png"
    final_bg.save(path)
    return str(path)


def create_video(slide_paths, audio_paths, output_path, video_type):
    print(f"🎬 Creating {video_type} video...")
    if not slide_paths or not audio_paths or len(slide_paths) != len(audio_paths):
        raise ValueError("Mismatch between slides and audio clips.")

    image_clips = []
    for img_path, audio_path in zip(slide_paths, audio_paths):
        audio_clip = AudioFileClip(str(audio_path))
        duration = audio_clip.duration + 0.5
        img_clip = (
            ImageClip(img_path)
            .set_duration(duration)
            .set_audio(audio_clip)
            .fadein(0.5)
            .fadeout(0.5)
        )
        image_clips.append(img_clip)

    final_video = concatenate_videoclips(image_clips, method="compose")

    if BACKGROUND_MUSIC_PATH.exists():
        bg_music = AudioFileClip(str(BACKGROUND_MUSIC_PATH)).volumex(0.05)
        if bg_music.duration < final_video.duration:
            bg_music = bg_music.fx(vfx.loop, duration=final_video.duration)
        else:
            bg_music = bg_music.subclip(0, final_video.duration)
        final_video = final_video.set_audio(CompositeAudioClip([final_video.audio.volumex(1.2), bg_music]))

    final_video.write_videofile(
        str(output_path),
        fps=24,
        codec="libx264",
        audio_codec="aac",
        audio_bitrate="192k",
        preset="medium",
        threads=4
    )
    print(f"✅ {video_type.capitalize()} video created successfully!")
