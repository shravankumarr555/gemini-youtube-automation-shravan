# FILE: src/generator.py (Real Stock Video + Kanglish + Edge-TTS)

import os
import json
import time
import random
import asyncio
import requests
import edge_tts
from io import BytesIO
from google import genai
from gtts import gTTS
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
KANNADA_FONT = ASSETS_PATH / "fonts/kannada.ttf"
FONT_FILE = KANNADA_FONT if KANNADA_FONT.exists() else (ASSETS_PATH / "fonts/arial.ttf")
BACKGROUND_MUSIC_PATH = ASSETS_PATH / "music/bg_music.mp3"
FALLBACK_THUMBNAIL_FONT = ImageFont.load_default()
YOUR_NAME = "Auto Kannada"
EDGE_VOICE = "kn-IN-GaganNeural"

if os.name == 'posix':
    change_settings({"IMAGEMAGICK_BINARY": "/usr/bin/convert"})


def download_stock_video(query, video_type, save_path):
    """Downloads a moving stock video clip from Pixabay or Pexels."""
    pixabay_key = os.getenv("PIXABAY_API_KEY")
    pexels_api_key = os.getenv("PEXELS_API_KEY")

    if pixabay_key:
        try:
            params = {
                "key": pixabay_key,
                "q": query,
                "per_page": 5,
                "safesearch": "true",
            }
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
                    vid_url = hd_files[0]["link"]
                    vid_resp = requests.get(vid_url, timeout=30)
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


async def _edge_tts_save(text, mp3_path):
    communicate = edge_tts.Communicate(text, EDGE_VOICE)
    await communicate.save(mp3_path)


def text_to_speech(text, output_path):
    """Generates natural Kannada+English neural voice with gTTS fallback."""
    print("🎤 Generating natural Kannada+English voiceover...")
    temp_mp3_path = str(output_path).replace('.mp3', '_temp.mp3')
    wav_path = str(output_path.with_suffix('.wav'))

    try:
        asyncio.run(_edge_tts_save(text, temp_mp3_path))
        if os.path.getsize(temp_mp3_path) < 1024:
            raise RuntimeError("Empty Edge-TTS output")
    except Exception as e:
        print(f"⚠️ Edge-TTS fallback to gTTS ({e})")
        tts = gTTS(text=text, lang='kn', slow=False)
        tts.save(temp_mp3_path)

    audio = AudioSegment.from_mp3(temp_mp3_path)
    audio.export(wav_path, format="wav", codec="pcm_s16le")
    os.remove(temp_mp3_path)
    return Path(wav_path)


def generate_curriculum(previous_titles=None):
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    history = ""
    if previous_titles:
        formatted = "\n".join([f"{i+1}. {t}" for i, t in enumerate(previous_titles)])
        history = f"Already covered:\n{formatted}\nGenerate fresh topics.\n"

    prompt = f"""
    You are a popular Karnataka automobile YouTuber for '{YOUR_NAME}'.
    {history}
    Generate 10 catchy YouTube video topics about Indian cars, SUVs, EVs, bikes, mileage, and road reviews.
    Write every "title" in natural local Kannada mixed with everyday English auto words (Kanglish style, e.g., "Tata Nexon vs Brezza: ಯಾವುದು Best Family Car?").

    Respond with ONLY valid JSON containing "lessons": a list of 10 objects with keys:
    "chapter" (1), "part" (1 to 10), "title", "status" ("pending"), "youtube_id" (null).
    """
    response = client.models.generate_content(model='gemini-3.5-flash-lite', contents=prompt)
    return json.loads(response.text.strip().replace("```json", "").replace("```", ""))


def generate_lesson_content(lesson_title):
    print(f"🤖 Generating local Kannada+English script for: '{lesson_title}'...")
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    prompt = f"""
    You are a charismatic, friendly Karnataka automobile YouTuber on '{YOUR_NAME}'.
    Topic: '{lesson_title}'.

    STYLE RULES (VERY IMPORTANT):
    - Write like a real local Bengaluru/Karnataka YouTuber talking to friends—casual, energetic, and natural!
    - Mix local Kannada slang/spoken style with everyday English words (keep English words like Mileage, Price, Engine, Comfort, City traffic, Highway, EV, Best, Guys in English letters so it feels authentic and modern).
    - Example tone: "ನಮಸ್ಕಾರ guys! ಇವತ್ತು ನಾವು ನೋಡ್ತಿರೋದು India-ದ best mileage cars. City traffic ಅಲ್ಲಿ petrol price ನೋಡಿದ್ರೆ ತಲೆ ತಿರುಗುತ್ತೆ, ಅದಕ್ಕೆ ಈ cars ನಿಮಗೆ ತುಂಬಾ helpful ಆಗುತ್ತೆ!"
    - Keep each slide's "content" to 2 short, punchy spoken sentences (so it fits cleanly as bottom subtitles).

    Return ONLY valid JSON with three keys:
    1. "long_form_slides": A list of 5 to 6 scene objects. Each object must have:
       - "title": Short 2-4 word scene tag (Kannada + English mix).
       - "content": 2 short, punchy spoken sentences in local Kannada + English mix.
       - "image_query": A 2-3 word English stock video query (e.g., "car driving highway", "suv mountain road", "electric car charging", "car interior dashboard", "motorcycle riding").
    2. "short_form_highlight": A 1-2 sentence energetic Kannada + English hook for a YouTube Short.
    3. "hashtags": 5 space-separated hashtags.
    """
    response = client.models.generate_content(model='gemini-3.5-flash-lite', contents=prompt)
    return json.loads(response.text.strip().replace("```json", "").replace("```", ""))


def _wrap_text(draw, text, font, max_width):
    words = text.split()
    lines = []
    current = ""
    for word in words:
        test = f"{current} {word}".strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def generate_visuals(output_dir, video_type, slide_content=None, thumbnail_title=None, slide_number=0, total_slides=0):
    output_dir.mkdir(exist_ok=True, parents=True)
    is_thumbnail = thumbnail_title is not None
    width, height = (1920, 1080) if video_type == 'long' else (1080, 1920)
    title = thumbnail_title if is_thumbnail else slide_content.get("title", "")
    search_query = "sports car highway" if is_thumbnail else (slide_content.get("image_query") or "car driving")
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
            darken = Image.new('RGBA', (width, height), (0, 0, 0, 90))
            canvas = Image.alpha_composite(canvas, darken)
        else:
            canvas = Image.new('RGBA', (width, height), (15, 20, 32, 255))

    draw = ImageDraw.Draw(canvas)

    try:
        title_font = ImageFont.truetype(str(FONT_FILE), 44 if video_type == 'long' else 52)
        caption_font = ImageFont.truetype(str(FONT_FILE), 42 if video_type == 'long' else 48)
    except IOError:
        title_font = caption_font = FALLBACK_THUMBNAIL_FONT

    if is_thumbnail:
        lines = _wrap_text(draw, title, title_font, width * 0.85)
        line_h = title_font.getbbox("A")[3] + 20
        y = (height - len(lines) * line_h) / 2
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=title_font)
            x = (width - (bbox[2] - bbox[0])) / 2
            draw.text((x, y), line, font=title_font, fill=(255, 255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0, 255))
            y += line_h
        out_path = output_dir / f"{prefix}.png"
        canvas.convert("RGB").save(out_path)
        return str(out_path)

    # Top-left topic badge
    badge_text = f" {YOUR_NAME}  |  {title} "
    bbox = draw.textbbox((0, 0), badge_text, font=title_font)
    badge_w = min(bbox[2] - bbox[0] + 40, width - 80)
    badge_h = (bbox[3] - bbox[1]) + 28
    draw.rounded_rectangle([40, 40, 40 + badge_w, 40 + badge_h], radius=16, fill=(15, 23, 42, 200))
    draw.text((60, 52), badge_text, font=title_font, fill=(255, 215, 0, 255))

    # Bottom subtitle/caption bar
    content = slide_content.get("content", "")
    lines = _wrap_text(draw, content, caption_font, width * 0.86)
    line_h = caption_font.getbbox("A")[3] + 16
    box_h = len(lines) * line_h + 50
    box_top = height - box_h - (50 if video_type == 'long' else 180)
    draw.rounded_rectangle([60, box_top, width - 60, box_top + box_h], radius=20, fill=(0, 0, 0, 185))

    y = box_top + 25
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=caption_font)
        x = (width - (bbox[2] - bbox[0])) / 2
        draw.text((x, y), line, font=caption_font, fill=(255, 255, 255, 255))
        y += line_h

    out_path = output_dir / f"{prefix}.png"
    canvas.save(out_path)
    return str(out_path)


def create_video(slide_paths, audio_paths, output_path, video_type):
    print(f"🎬 Creating {video_type} video with moving footage...")
    width, height = (1920, 1080) if video_type == 'long' else (1080, 1920)
    clips = []

    for img_path, audio_path in zip(slide_paths, audio_paths):
        audio_clip = AudioFileClip(str(audio_path))
        duration = audio_clip.duration + 0.4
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
