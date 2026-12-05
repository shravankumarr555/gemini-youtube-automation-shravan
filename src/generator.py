# FILE: src/generator.py (AI Documentary Illustrations + Ken Burns Animation + Phonetic Edge-TTS)

import os
import json
import time
import random
import asyncio
import urllib.parse
import requests
import edge_tts
from io import BytesIO
from google import genai
from gtts import gTTS
from moviepy.editor import (
    AudioFileClip,
    ImageClip,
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
EDGE_VOICE = "kn-IN-SapnaNeural"  # Change to "kn-IN-GaganNeural" for male voice

if os.name == 'posix':
    change_settings({"IMAGEMAGICK_BINARY": "/usr/bin/convert"})


def generate_ai_scene_image(prompt, video_type, save_path):
    """Generates a custom animated-documentary style illustration using Pollinations (free, no key)."""
    width, height = (1280, 720) if video_type == 'long' else (720, 1280)
    styled_prompt = (
        f"{prompt}, clean 2D animated documentary illustration style, modern flat vector art, "
        f"cinematic lighting, Indian setting, rich colors, no text, no watermark"
    )
    encoded = urllib.parse.quote(styled_prompt)
    seed = random.randint(1, 999999)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&model=flux&nologo=true&seed={seed}"

    for attempt in range(3):
        try:
            resp = requests.get(url, timeout=60)
            if resp.status_code == 200 and len(resp.content) > 5000:
                img = Image.open(BytesIO(resp.content)).convert("RGB")
                target = (1920, 1080) if video_type == 'long' else (1080, 1920)
                img = img.resize(target, Image.LANCZOS)
                img.save(save_path)
                print(f"🎨 Generated AI scene: {save_path.name}")
                return True
        except Exception as e:
            print(f"⚠️ AI image attempt {attempt+1} failed: {e}")
            time.sleep(3)
    return False


async def _edge_tts_save(text, mp3_path):
    communicate = edge_tts.Communicate(text, EDGE_VOICE)
    await communicate.save(mp3_path)


def text_to_speech(text, output_path):
    """Generates smooth neural Kannada voiceover with normalized volume."""
    print("🎤 Generating neural Kannada voiceover...")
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
    audio = audio.normalize()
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
    You are an Indian automobile documentary YouTuber for '{YOUR_NAME}' (Kannada).
    {history}
    Generate 10 high-curiosity YouTube documentary topics about Indian cars, EVs, bikes, and brand battles.
    Write every "title" in natural local Kannada mixed with English auto words.

    Respond with ONLY valid JSON containing "lessons": a list of 10 objects with keys:
    "chapter" (1), "part" (1 to 10), "title", "status" ("pending"), "youtube_id" (null).
    """
    response = client.models.generate_content(model='gemini-3.5-flash-lite', contents=prompt)
    return json.loads(response.text.strip().replace("```json", "").replace("```", ""))


def generate_lesson_content(lesson_title):
    print(f"🤖 Generating documentary script + AI scene prompts for: '{lesson_title}'...")
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    prompt = f"""
    You are scripting an Indian automobile animated documentary for '{YOUR_NAME}' (Kannada).
    Topic: '{lesson_title}'.

    STORY STRUCTURE:
    1. Scene 1 (Hook): Jump straight into a vivid real-life scenario in Karnataka (e.g., 11:30 PM on a Bengaluru road, electric scooter stops with 40% battery). NO channel welcome intro.
    2. Scene 2 (Stakes): Indian EV market stats + why buyers are confused (TVS legacy vs Ather tech).
    3. Scenes 3 to 7 (Story + Personas + Real Specs): Alternate between TVS iQube/Orbiter and Ather 450/Rizta using real prices/ranges and everyday Indian personas.
    4. Scene 8 (Outro): Ask viewers which scooter they would pick and to comment below.

    CRITICAL VOICE & CAPTION RULES:
    - "content": For ON-SCREEN CAPTIONS. Write 2 short, punchy sentences in natural Karnataka Kannada mixed with English words (e.g., "ರಾತ್ರಿ 11:30 ಗಂಟೆ! Battery 40% ಇದ್ರೂ Scooter ಸಡನ್ ಆಗಿ ನಿಂತುಹೋಯ್ತು!").
    - "narration": For VOICEOVER ONLY. Write the EXACT SAME 2 sentences, but write EVERY English word and number phonetically in Kannada script so the Kannada neural voice reads it smoothly without stumbling (e.g., "ರಾತ್ರಿ ಹನ್ನೊಂದು ಮೂವತ್ತು ಗಂಟೆ! ಬ್ಯಾಟರಿ ನಲವತ್ತು ಪರ್ಸೆಂಟ್ ಇದ್ರೂ ಸ್ಕೂಟರ್ ಸಡನ್ ಆಗಿ ನಿಂತುಹೋಯ್ತು!").
    - "scene_prompt": Detailed English visual prompt describing the animated scene (e.g., "Young Indian woman standing next to an electric scooter on a quiet Bengaluru street at night under streetlights, worried expression").

    Return ONLY valid JSON with three keys:
    1. "long_form_slides": List of 8 scene objects, each with "title" (2-4 words), "content", "narration", and "scene_prompt".
    2. "short_form_highlight": 2-sentence Kannada+English caption hook.
    3. "short_form_narration": Same hook in pure phonetic Kannada script for voiceover.
    4. "hashtags": 5 space-separated hashtags.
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
    lines, current = [], []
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
    prefix = "thumbnail" if is_thumbnail else f"slide_{slide_number:02d}"

    scene_prompt = (
        "Two futuristic Indian electric scooters side by side in a dramatic neon-lit studio, TVS vs Ather"
        if is_thumbnail
        else slide_content.get("scene_prompt", "Modern Indian electric scooter on Bengaluru street")
    )
    bg_path = output_dir / f"{prefix}_bg.png"
    has_ai_bg = generate_ai_scene_image(scene_prompt, video_type, bg_path)

    if is_thumbnail:
        canvas = Image.open(bg_path).convert("RGBA") if has_ai_bg else Image.new('RGBA', (width, height), (15, 20, 32, 255))
        canvas = Image.alpha_composite(canvas, Image.new('RGBA', (width, height), (0, 0, 0, 90)))
        draw = ImageDraw.Draw(canvas)
        title_kn, title_en = _load_fonts(64 if video_type == 'long' else 72)
        lines = _wrap_mixed_text(draw, title, title_kn, title_en, width * 0.85)
        line_h = 88
        y = (height - len(lines) * line_h) / 2
        for words in lines:
            w = _measure_mixed_line(draw, words, title_kn, title_en)
            _draw_mixed_line(draw, words, (width - w) / 2, y, title_kn, title_en, (255, 255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0, 255))
            y += line_h
        out_path = output_dir / f"{prefix}.png"
        canvas.convert("RGB").save(out_path)
        return str(out_path)

    # Transparent overlay so the AI background can zoom smoothly underneath
    canvas = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    title_kn, title_en = _load_fonts(34 if video_type == 'long' else 40)
    cap_kn, cap_en = _load_fonts(40 if video_type == 'long' else 46)

    badge_words = title.split()
    badge_w = min(_measure_mixed_line(draw, badge_words, title_kn, title_en) + 40, width - 80)
    draw.rounded_rectangle([40, 36, 40 + badge_w, 92], radius=12, fill=(10, 15, 28, 185))
    _draw_mixed_line(draw, badge_words, 60, 46, title_kn, title_en, (255, 215, 0, 255))

    content = slide_content.get("content", "")
    lines = _wrap_mixed_text(draw, content, cap_kn, cap_en, width * 0.86)
    line_h = 58
    box_h = len(lines) * line_h + 36
    box_top = height - box_h - (45 if video_type == 'long' else 180)
    draw.rounded_rectangle([80, box_top, width - 80, box_top + box_h], radius=16, fill=(0, 0, 0, 165))

    y = box_top + 18
    for words in lines:
        w = _measure_mixed_line(draw, words, cap_kn, cap_en)
        _draw_mixed_line(draw, words, (width - w) / 2, y, cap_kn, cap_en, (255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255))
        y += line_h

    out_path = output_dir / f"{prefix}.png"
    canvas.save(out_path)
    return str(out_path)


def create_video(slide_paths, audio_paths, output_path, video_type):
    print(f"🎬 Animating {video_type} documentary video...")
    width, height = (1920, 1080) if video_type == 'long' else (1080, 1920)
    clips = []

    for img_path, audio_path in zip(slide_paths, audio_paths):
        audio_clip = AudioFileClip(str(audio_path))
        duration = audio_clip.duration + 0.3
        bg_img_path = Path(img_path).with_name(Path(img_path).stem + "_bg.png")

        if bg_img_path.exists():
            # Smooth Ken Burns zoom-in on the AI illustration while subtitles stay steady
            bg_clip = (
                ImageClip(str(bg_img_path))
                .set_duration(duration)
                .resize(lambda t, d=duration: 1.0 + 0.08 * (t / d))
                .set_position(('center', 'center'))
            )
            overlay = ImageClip(img_path).set_duration(duration)
            scene = CompositeVideoClip([bg_clip, overlay], size=(width, height)).set_audio(audio_clip)
        else:
            scene = ImageClip(img_path).set_duration(duration).set_audio(audio_clip)

        scene = scene.fadein(0.3).fadeout(0.3)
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
        preset="veryfast",
        threads=4
    )
    print(f"✅ {video_type.capitalize()} video created successfully!")
