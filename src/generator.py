# FILE: src/generator.py (Documentary Style + Dual Fonts + Normalized gTTS + Stock Video)

import os
import json
import time
import random
import requests
from io import BytesIO
from google import genai
from gtts import gTTS
from gtts.tts import gTTSError
from moviepy.editor import (
    AudioFileClip,
    ImageClip,
    VideoFileClip,
    CompositeAudioClip,
    CompositeVideoClip,
    concatenate_videoclips,
    vfx,
)
from moviepy.config import change_settings
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
from pydub import AudioSegment

ASSETS_PATH = Path("assets")
KANNADA_FONT_PATH = ASSETS_PATH / "fonts/kannada.ttf"
ENGLISH_FONT_PATH = ASSETS_PATH / "fonts/english.ttf"
FALLBACK_FONT_PATH = ASSETS_PATH / "fonts/arial.ttf"
BACKGROUND_MUSIC_PATH = ASSETS_PATH / "music/bg_music.mp3"
FALLBACK_THUMBNAIL_FONT = ImageFont.load_default()
YOUR_NAME = "Auto Kannada"

TTS_MAX_ATTEMPTS = 5
TTS_BACKOFF_SECONDS = 5
TTS_MIN_GAP_SECONDS = 2
_last_tts_request = 0.0

if os.name == 'posix':
    change_settings({"IMAGEMAGICK_BINARY": "/usr/bin/convert"})


def download_stock_video(query, video_type, save_path):
    """Downloads a moving stock video clip from Pixabay or Pexels."""
    pixabay_key = os.getenv("PIXABAY_API_KEY")
    pexels_api_key = os.getenv("PEXELS_API_KEY")

    if pixabay_key:
        try:
            params = {"key": pixabay_key, "q": query, "per_page": 5, "safesearch": "true"}
            resp = requests.get("https://pixabay.com/api/videos/", params=params, timeout=15)
            resp.raise_for_status()
            hits = resp.json().get("hits", [])
            if hits:
                videos = random.choice(hits[:3]).get("videos", {})
                vid_url = (videos.get("medium") or videos.get("small") or {}).get("url")
                if vid_url:
                    vid_resp = requests.get(vid_url, timeout=30)
                    vid_resp.raise_for_status()
                    with open(save_path, "wb") as f:
                        f.write(vid_resp.content)
                    print(f"🎞️ Downloaded Pixabay video for '{query}'")
                    return True
        except Exception as e:
            print(f"⚠️ Pixabay video warning for '{query}': {e}")

    if pexels_api_key:
        orientation = 'landscape' if video_type == 'long' else 'portrait'
        try:
            headers = {"Authorization": pexels_api_key}
            params = {"query": query, "per_page": 5, "orientation": orientation}
            resp = requests.get("https://api.pexels.com/videos/search", headers=headers, params=params, timeout=15)
            resp.raise_for_status()
            videos = resp.json().get("videos", [])
            if videos:
                files = random.choice(videos[:3]).get("video_files", [])
                hd_files = [f for f in files if f.get("width", 0) >= 720] or files
                if hd_files:
                    vid_resp = requests.get(hd_files[0]["link"], timeout=30)
                    vid_resp.raise_for_status()
                    with open(save_path, "wb") as f:
                        f.write(vid_resp.content)
                    print(f"🎞️ Downloaded Pexels video for '{query}'")
                    return True
        except Exception as e:
            print(f"⚠️ Pexels video warning for '{query}': {e}")

    return False


def get_stock_image(query, video_type):
    """Fallback static stock photo if no video clip is found."""
    pixabay_key = os.getenv("PIXABAY_API_KEY")
    pexels_api_key = os.getenv("PEXELS_API_KEY")

    if pixabay_key:
        try:
            orientation = 'horizontal' if video_type == 'long' else 'vertical'
            params = {"key": pixabay_key, "q": query, "image_type": "photo", "orientation": orientation, "per_page": 3}
            resp = requests.get("https://pixabay.com/api/", params=params, timeout=15)
            resp.raise_for_status()
            hits = resp.json().get("hits", [])
            if hits:
                img_resp = requests.get(hits[0]["largeImageURL"], timeout=15)
                img_resp.raise_for_status()
                return Image.open(BytesIO(img_resp.content)).convert("RGBA")
        except Exception as e:
            print(f"⚠️ Pixabay photo warning: {e}")

    if pexels_api_key:
        try:
            orientation = 'landscape' if video_type == 'long' else 'portrait'
            headers = {"Authorization": pexels_api_key}
            params = {"query": query, "per_page": 1, "orientation": orientation}
            resp = requests.get("https://api.pexels.com/v1/search", headers=headers, params=params, timeout=15)
            resp.raise_for_status()
            photos = resp.json().get('photos', [])
            if photos:
                img_resp = requests.get(photos[0]['src']['large2x'], timeout=15)
                img_resp.raise_for_status()
                return Image.open(BytesIO(img_resp.content)).convert("RGBA")
        except Exception as e:
            print(f"⚠️ Pexels photo warning: {e}")

    return None


def _throttle_tts():
    global _last_tts_request
    elapsed = time.monotonic() - _last_tts_request
    if elapsed < TTS_MIN_GAP_SECONDS:
        time.sleep(TTS_MIN_GAP_SECONDS - elapsed)
    _last_tts_request = time.monotonic()


def text_to_speech(text, output_path):
    """Converts Kannada+English script to clear, volume-normalized speech via gTTS."""
    print("🎤 Generating clear Kannada voiceover...")
    temp_mp3_path = str(output_path).replace('.mp3', '_temp.mp3')
    wav_path = str(output_path.with_suffix('.wav'))

    for attempt in range(1, TTS_MAX_ATTEMPTS + 1):
        try:
            _throttle_tts()
            tts = gTTS(text=text, lang='kn', slow=False)
            tts.save(temp_mp3_path)

            if os.path.getsize(temp_mp3_path) < 1024:
                raise gTTSError("Empty audio file")

            audio = AudioSegment.from_mp3(temp_mp3_path)
            audio = audio.normalize()
            audio.export(wav_path, format="wav", codec="pcm_s16le")
            os.remove(temp_mp3_path)
            return Path(wav_path)
        except Exception as e:
            if os.path.exists(temp_mp3_path):
                os.remove(temp_mp3_path)
            if attempt == TTS_MAX_ATTEMPTS:
                raise
            time.sleep(TTS_BACKOFF_SECONDS * (2 ** (attempt - 1)) + random.uniform(0, 2))


def generate_curriculum(previous_titles=None):
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    history = ""
    if previous_titles:
        formatted = "\n".join([f"{i+1}. {t}" for i, t in enumerate(previous_titles)])
        history = f"Already covered:\n{formatted}\nGenerate fresh topics.\n"

    prompt = f"""
    You are an Indian automobile documentary YouTuber for '{YOUR_NAME}' (Kannada).
    {history}
    Generate 10 high-curiosity YouTube documentary topics about Indian cars, EVs, bikes, and brand battles (e.g., Tata vs Mahindra, TVS iQube vs Ather, Royal Enfield vs Honda, EV vs Petrol).
    Write every "title" in natural local Kannada mixed with English auto words.

    Respond with ONLY valid JSON containing "lessons": a list of 10 objects with keys:
    "chapter" (1), "part" (1 to 10), "title", "status" ("pending"), "youtube_id" (null).
    """
    response = client.models.generate_content(model='gemini-3.5-flash-lite', contents=prompt)
    return json.loads(response.text.strip().replace("```json", "").replace("```", ""))


def generate_lesson_content(lesson_title):
    print(f"🤖 Generating documentary script for: '{lesson_title}'...")
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    prompt = f"""
    You are scripting an Indian automobile documentary video for the Kannada channel '{YOUR_NAME}'.
    Topic: '{lesson_title}'.

    STRUCTURE (FOLLOW THIS EXACT DOCUMENTARY FORMULA):
    1. Scene 1 (Hook): Jump straight into a vivid real-life scenario in Karnataka (e.g., late night on a Bengaluru/Mysuru road, sudden breakdown, or buying dilemma). NO "Welcome to my channel" intro.
    2. Scene 2 (Market Stakes): Share real Indian market trends/pain points (range anxiety, service, price) and frame the core comparison/battle.
    3. Scenes 3 to 7 (Story + Personas + Real Specs): Alternate between the brands/models with real prices/numbers and short relatable human examples (like a Bengaluru software engineer, a family going shopping, or a daily office commuter).
    4. Scene 8 (Outro Question): End by asking viewers which one they would pick and to comment their experience below.

    LANGUAGE & SUBTITLE RULES:
    - Write in natural, conversational Karnataka Kannada mixed with everyday English words (Price, Mileage, Range, Battery, Service, Traffic, Best, Guys).
    - Keep each scene's "content" to 2 short, punchy spoken sentences (so subtitles stay clean and readable on screen).
    - Give each scene a DIFFERENT 2-3 word English "image_query" so the background video keeps changing.

    Return ONLY valid JSON with three keys:
    1. "long_form_slides": List of 8 scene objects, each with:
       - "title": Short 2-4 word chapter tag (Kannada + English).
       - "content": 2 short, punchy spoken sentences in local Kannada + English mix.
       - "image_query": Unique 2-3 word English stock video query (e.g., "electric scooter night", "city traffic india", "scooter charging", "family riding scooter", "motorcycle road", "repair garage").
    2. "short_form_highlight": A punchy 2-sentence Kannada + English hook for a YouTube Short.
    3. "hashtags": 5 space-separated hashtags.
    """
    response = client.models.generate_content(model='gemini-3.5-flash-lite', contents=prompt)
    return json.loads(response.text.strip().replace("```json", "").replace("```", ""))


def _load_fonts(size):
    kn_path = KANNADA_FONT_PATH if KANNADA_FONT_PATH.exists() else FALLBACK_FONT_PATH
    en_path = ENGLISH_FONT_PATH if ENGLISH_FONT_PATH.exists() else FALLBACK_FONT_PATH
    try:
        kn_font = ImageFont.truetype(str(kn_path), size)
    except IOError:
        kn_font = FALLBACK_THUMBNAIL_FONT
    try:
        en_font = ImageFont.truetype(str(en_path), size)
    except IOError:
        en_font = FALLBACK_THUMBNAIL_FONT
    return kn_font, en_font


def _is_kannada(word):
    return any('\u0c80' <= ch <= '\u0cff' for ch in word)


def _measure_mixed_line(draw, words, kn_font, en_font):
    total_w = 0
    space_w = draw.textbbox((0, 0), " ", font=en_font)[2]
    for i, w in enumerate(words):
        font = kn_font if _is_kannada(w) else en_font
        bbox = draw.textbbox((0, 0), w, font=font)
        total_w += (bbox[2] - bbox[0])
        if i < len(words) - 1:
            total_w += space_w
    return total_w


def _wrap_mixed_text(draw, text, kn_font, en_font, max_width):
    lines = []
    current = []
    for word in text.split():
        test = current + [word]
        if _measure_mixed_line(draw, test, kn_font, en_font) <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = [word]
    if current:
        lines.append(current)
    return lines


def _draw_mixed_line(draw, words, x, y, kn_font, en_font, fill, stroke_width=0, stroke_fill=None):
    space_w = draw.textbbox((0, 0), " ", font=en_font)[2]
    cursor_x = x
    for w in words:
        font = kn_font if _is_kannada(w) else en_font
        bbox = draw.textbbox((0, 0), w, font=font)
        draw.text((cursor_x, y), w, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)
        cursor_x += (bbox[2] - bbox[0]) + space_w


def generate_visuals(output_dir, video_type, slide_content=None, thumbnail_title=None, slide_number=0, total_slides=0):
    output_dir.mkdir(exist_ok=True, parents=True)
    is_thumbnail = thumbnail_title is not None
    width, height = (1920, 1080) if video_type == 'long' else (1080, 1920)
    title = thumbnail_title if is_thumbnail else slide_content.get("title", "")
    search_query = "electric scooter road" if is_thumbnail else (slide_content.get("image_query") or "scooter road")
    prefix = "thumbnail" if is_thumbnail else f"slide_{slide_number:02d}"

    has_video = False
    if not is_thumbnail:
        bg_video_path = output_dir / f"{prefix}_bg.mp4"
        has_video = download_stock_video(search_query, video_type, bg_video_path)

    if has_video:
        canvas = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    else:
        bg_img = get_stock_image(search_query, video_type)
        if bg_img:
            canvas = bg_img.resize((width, height))
            canvas = Image.alpha_composite(canvas, Image.new('RGBA', (width, height), (0, 0, 0, 70)))
        else:
            canvas = Image.new('RGBA', (width, height), (15, 20, 32, 255))

    draw = ImageDraw.Draw(canvas)
    title_kn, title_en = _load_fonts(36 if video_type == 'long' else 42)
    cap_kn, cap_en = _load_fonts(42 if video_type == 'long' else 48)

    if is_thumbnail:
        lines = _wrap_mixed_text(draw, title, title_kn, title_en, width * 0.85)
        line_h = 65
        y = (height - len(lines) * line_h) / 2
        for words in lines:
            w = _measure_mixed_line(draw, words, title_kn, title_en)
            _draw_mixed_line(draw, words, (width - w) / 2, y, title_kn, title_en, (255, 255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0, 255))
            y += line_h
        out_path = output_dir / f"{prefix}.png"
        canvas.convert("RGB").save(out_path)
        return str(out_path)

    # Small subtle chapter tag in top-left corner
    badge_words = title.split()
    badge_w = min(_measure_mixed_line(draw, badge_words, title_kn, title_en) + 40, width - 80)
    draw.rounded_rectangle([40, 36, 40 + badge_w, 96], radius=12, fill=(10, 15, 28, 175))
    _draw_mixed_line(draw, badge_words, 60, 46, title_kn, title_en, (255, 215, 0, 255))

    # Sleek documentary-style outlined captions at the bottom
    content = slide_content.get("content", "")
    lines = _wrap_mixed_text(draw, content, cap_kn, cap_en, width * 0.86)
    line_h = 60
    box_h = len(lines) * line_h + 36
    box_top = height - box_h - (45 if video_type == 'long' else 180)
    draw.rounded_rectangle([80, box_top, width - 80, box_top + box_h], radius=16, fill=(0, 0, 0, 155))

    y = box_top + 18
    for words in lines:
        w = _measure_mixed_line(draw, words, cap_kn, cap_en)
        _draw_mixed_line(draw, words, (width - w) / 2, y, cap_kn, cap_en, (255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255))
        y += line_h

    out_path = output_dir / f"{prefix}.png"
    canvas.save(out_path)
    return str(out_path)


def create_video(slide_paths, audio_paths, output_path, video_type):
    print(f"🎬 Creating {video_type} documentary video...")
    width, height = (1920, 1080) if video_type == 'long' else (1080, 1920)
    clips = []

    for img_path, audio_path in zip(slide_paths, audio_paths):
        audio_clip = AudioFileClip(str(audio_path))
        duration = audio_clip.duration + 0.3
        bg_video_path = Path(img_path).with_name(Path(img_path).stem + "_bg.mp4")

        if bg_video_path.exists():
            vid = VideoFileClip(str(bg_video_path)).without_audio()
            w, h = vid.size
            scale = max(width / w, height / h)
            vid = vid.resize(scale).crop(x_center=(w * scale) / 2, y_center=(h * scale) / 2, width=width, height=height)
            if vid.duration < duration:
                vid = vid.fx(vfx.loop, duration=duration)
            else:
                vid = vid.subclip(0, duration)
            overlay = ImageClip(img_path).set_duration(duration)
            scene = CompositeVideoClip([vid, overlay]).set_audio(audio_clip)
        else:
            scene = ImageClip(img_path).set_duration(duration).set_audio(audio_clip)

        clips.append(scene)

    final_video = concatenate_videoclips(clips, method="compose")

    if BACKGROUND_MUSIC_PATH.exists():
        bg_music = AudioFileClip(str(BACKGROUND_MUSIC_PATH)).volumex(0.02)
        if bg_music.duration < final_video.duration:
            bg_music = bg_music.fx(vfx.loop, duration=final_video.duration)
        else:
            bg_music = bg_music.subclip(0, final_video.duration)
        final_video = final_video.set_audio(CompositeAudioClip([final_video.audio.volumex(1.4), bg_music]))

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
