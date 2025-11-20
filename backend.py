import os
import io
import re
import uuid
import json
import base64
import shutil
import asyncio
import requests
from pathlib import Path
from typing import Optional, List, Tuple

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from PIL import Image, ImageDraw, ImageFont
from openai import OpenAI

# ============================================================
# CONFIG
# ============================================================
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
# PEXELS_API_KEY = os.getenv("PEXELS_API_KEY")
PEXELS_API_KEY="RRejtGFGvw4BZDKWA6BR5sQFEvqQtguqUHPVRvhDfzPKBPX2V4SwuUdc"

if not OPENAI_API_KEY:
    raise RuntimeError("ERROR: Set OPENAI_API_KEY env variable.")

if not PEXELS_API_KEY:
    raise RuntimeError("ERROR: Set PEXELS_API_KEY env variable.")

client = OpenAI(api_key=OPENAI_API_KEY)

BASE_DIR = Path(__file__).parent.resolve()
STATIC_DIR = BASE_DIR / "static"
UPLOADS_DIR = STATIC_DIR / "uploads"
OUT_DIR = STATIC_DIR / "assembled_posts"

for d in (STATIC_DIR, UPLOADS_DIR, OUT_DIR):
    d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Smart Pexels + GPT Layout Generator")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ============================================================
# UTILS
# ============================================================
def save_upload_file(upload: UploadFile, dest_dir: Path) -> Path:
    """Save UploadFile locally."""
    filename = f"{uuid.uuid4().hex}_{upload.filename}"
    dest = dest_dir / filename
    with dest.open("wb") as f:
        shutil.copyfileobj(upload.file, f)
    return dest

def download_image(url: str, dest_dir: Path) -> Path:
    """Download an image from URL and save it locally."""
    filename = f"{uuid.uuid4().hex}.jpg"
    dest = dest_dir / filename

    r = requests.get(url, stream=True)
    if r.status_code != 200:
        raise RuntimeError("Failed to download image from Pexels")

    with open(dest, "wb") as f:
        shutil.copyfileobj(r.raw, f)

    return dest

def file_to_data_url(path: Path) -> str:
    mime = "image/jpeg"
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    return f"data:{mime};base64,{b64}"

def hex_to_rgb(hex_color: str):
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

def wrap_text(draw: ImageDraw, text, font, max_width):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=font) <= max_width:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

# ============================================================
#  PEXELS FETCH
# ============================================================
def fetch_image_from_pexels(theme: str) -> Path:
    print(f"Fetching image for theme: {theme}")
    url = "https://api.pexels.com/v1/search"
    headers = {"Authorization": PEXELS_API_KEY}
    params = {"query": theme, "per_page": 1}

    r = requests.get(url, headers=headers, params=params)
    if r.status_code != 200:
        raise RuntimeError("Pexels API error!")

    data = r.json()
    if not data["photos"]:
        raise RuntimeError("No images found on Pexels.")

    img_url = data["photos"][0]["src"]["original"]
    return download_image(img_url, UPLOADS_DIR)

# ============================================================
# GPT VISION — CAPTION + DESIGN PARAMETERS
# ============================================================
async def generate_caption_and_design_with_vision(
    brief: str,
    poster_theme: str,
    main_data_url: str,
    logo_data_url: str,
    footer_data_url: str,
):
    system_prompt = """
You are a senior creative director and graphic designer.

Analyze the MAIN IMAGE + LOGO + FOOTER and produce STRICT JSON:

{
  "caption": "...",
  "hashtags": ["#a","#b"],
  "cta": "...",

  "design": {
    "background_color": "#rrggbb",
    "accent_color": "#rrggbb",
    "font_color": "#rrggbb",
    "font_family": "arial.ttf",
    "text_alignment": "center",

    "layout": {
      "logo":      { "x_pct":5, "y_pct":3,  "w_pct":25, "h_pct":10 },
      "main_image":{ "x_pct":5, "y_pct":15, "w_pct":90, "h_pct":45 },
      "caption":   { "x_pct":5, "y_pct":62, "wrap_pct":90, "max_h_pct":20 },
      "footer":    { "x_pct":0, "y_pct":85, "w_pct":100, "h_pct":15 }
    }
  }
}

RULES:
- Use design appropriate for theme (medical / real estate / industrial / education / etc).
- Layout MUST be proportional and clean.
- No markdown. Only JSON.
"""

    # Build Vision input
    content = [
        {"type": "input_text", "text": f"Brief: {brief}\nTheme: {poster_theme}"},
        {"type": "input_image", "image_url": {"url": main_data_url}},
        {"type": "input_image", "image_url": {"url": logo_data_url}},
        {"type": "input_image", "image_url": {"url": footer_data_url}},
    ]

    try:
        resp = await asyncio.to_thread(
            lambda: client.responses.create(
                model="gpt-4.1-mini",
                input=content,
                system=system_prompt,
                max_output_tokens=900,
            )
        )

        raw = resp.output_text.strip()
        raw = re.sub(r"^```json|```$", "", raw, flags=re.MULTILINE).strip()

        parsed = json.loads(raw)
        return parsed

    except Exception as e:
        print("GPT Vision failed:", e)
        # fallback minimal
        return {
            "caption": brief,
            "hashtags": [],
            "cta": "",
            "design": {
                "background_color": "#ffffff",
                "accent_color": "#007bff",
                "font_color": "#000000",
                "font_family": "arial.ttf",
                "text_alignment": "center",
                "layout": {
                    "logo": {"x_pct":5,"y_pct":3,"w_pct":25,"h_pct":10},
                    "main_image":{"x_pct":5,"y_pct":15,"w_pct":90,"h_pct":45},
                    "caption":{"x_pct":5,"y_pct":62,"wrap_pct":90,"max_h_pct":20},
                    "footer":{"x_pct":0,"y_pct":85,"w_pct":100,"h_pct":15},
                }
            }
        }

# ============================================================
# RENDER FINAL 1080 × 1080 PNG
# ============================================================
def render_post_1080(
    main_path: Path,
    logo_path: Path,
    footer_path: Path,
    caption: str,
    cta: str,
    design: dict,
    out_path: Path
):
    W, H = 1080, 1080

    bg = hex_to_rgb(design["background_color"])
    font_color = hex_to_rgb(design["font_color"])
    accent = hex_to_rgb(design["accent_color"])
    layout = design["layout"]

    canvas = Image.new("RGBA", (W, H), bg + (255,))
    draw = ImageDraw.Draw(canvas)

    def load_rgba(path: Path):
        return Image.open(path).convert("RGBA")

    main_img = load_rgba(main_path)
    logo_img = load_rgba(logo_path)
    footer_img = load_rgba(footer_path)

    def paste_pct(img, key):
        block = layout[key]
        x = int(W * block["x_pct"] / 100)
        y = int(H * block["y_pct"] / 100)
        w = int(W * block["w_pct"] / 100)
        h = int(H * block["h_pct"] / 100)
        resized = img.resize((w, h), Image.LANCZOS)
        canvas.alpha_composite(resized, (x, y))
        return x, y, w, h

    paste_pct(logo_img, "logo")
    main_x, main_y, main_w, main_h = paste_pct(main_img, "main_image")
    paste_pct(footer_img, "footer")

    cap = layout["caption"]
    cx = int(W * cap["x_pct"] / 100)
    cy = int(H * cap["y_pct"] / 100)
    wrap_w = int(W * cap["wrap_pct"] / 100)
    max_h = int(H * cap["max_h_pct"] / 100)

    # Auto font size
    for size in range(48, 16, -2):
        font = ImageFont.truetype(design["font_family"], size)
        lines = wrap_text(draw, caption, font, wrap_w)
        tot_h = len(lines) * (size + 6)
        if tot_h <= max_h:
            break

    text_align = design.get("text_alignment", "center")

    y = cy
    for line in lines:
        tw = draw.textlength(line, font=font)
        if text_align == "center":
            tx = cx + (wrap_w - tw)//2
        else:
            tx = cx
        draw.text((tx, y), line, font=font, fill=font_color)
        y += size + 6

    if cta:
        font_cta = ImageFont.truetype(design["font_family"], 34)
        ctw = draw.textlength(cta, font=font_cta)
        ctx = cx + (wrap_w - ctw)//2
        draw.text((ctx, y + 10), cta, font=font_cta, fill=accent)

    canvas.convert("RGB").save(out_path, "PNG", quality=95)

# ============================================================
# FASTAPI ENDPOINT
# ============================================================
@app.post("/health")
async def health_check():
    return {"status": "ok"}

@app.post("/generate_post")
async def generate_post(
    brief: str = Form(...),
    poster_theme: str = Form(...),
    logo: UploadFile = File(...),
    footer: UploadFile = File(...),
):
    # 1) Fetch image from Pexels
    main_path = fetch_image_from_pexels(poster_theme)

    # 2) Save logo/footer
    logo_path = save_upload_file(logo, UPLOADS_DIR)
    footer_path = save_upload_file(footer, UPLOADS_DIR)

    # 3) Encode for GPT Vision
    main_url = file_to_data_url(main_path)
    logo_url = file_to_data_url(logo_path)
    footer_url = file_to_data_url(footer_path)

    # 4) GPT Vision analysis
    data = await generate_caption_and_design_with_vision(
        brief=brief,
        poster_theme=poster_theme,
        main_data_url=main_url,
        logo_data_url=logo_url,
        footer_data_url=footer_url,
    )

    caption = data["caption"]
    hashtags = data["hashtags"]
    cta = data["cta"]
    design = data["design"]

    # 5) Render final image
    out_name = f"{uuid.uuid4().hex}_final.png"
    out_path = OUT_DIR / out_name

    render_post_1080(
        main_path,
        logo_path,
        footer_path,
        caption,
        cta,
        design,
        out_path
    )

    return {
        "status": "success",
        "image_url": f"/static/assembled_posts/{out_name}",
        "caption": caption,
        "hashtags": hashtags,
        "cta": cta,
        "design": design
    }
