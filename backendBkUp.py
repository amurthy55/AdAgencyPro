import os
import io
import re
import uuid
import json
import base64
import shutil
import asyncio
from pathlib import Path
from typing import Optional, List, Tuple

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from PIL import Image, ImageDraw, ImageFont
from openai import OpenAI

# =========================
# Config & folders
# =========================
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")  # set in env
print(OPENAI_API_KEY)
if not OPENAI_API_KEY:
    raise RuntimeError("Set OPENAI_API_KEY env variable before running the app.")

client = OpenAI(api_key=OPENAI_API_KEY)

BASE_DIR = Path(__file__).parent.resolve()
STATIC_DIR = BASE_DIR / "static"
UPLOADS_DIR = STATIC_DIR / "uploads"
OUT_DIR = STATIC_DIR / "assembled_posts"

for d in (STATIC_DIR, UPLOADS_DIR, OUT_DIR):
    d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Design-aware Post Generator")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# =========================
# Utils
# =========================
def save_upload_file(upload: UploadFile, dest_dir: Path) -> Path:
    """Save UploadFile to disk and return absolute path."""
    filename = f"{uuid.uuid4().hex}_{upload.filename}"
    dest = dest_dir / filename
    with dest.open("wb") as f:
        shutil.copyfileobj(upload.file, f)
    return dest

def file_to_data_url(path: Path) -> str:
    """Convert image file to data URL (for GPT vision)."""
    mime = "image/png"
    suf = path.suffix.lower()
    if suf in [".jpg", ".jpeg"]:
        mime = "image/jpeg"
    elif suf == ".webp":
        mime = "image/webp"
    elif suf == ".png":
        mime = "image/png"
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return f"data:{mime};base64,{b64}"

def hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> List[str]:
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=font) <= max_width:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

# =========================
# OpenAI (Vision + Text) — returns JSON (caption, hashtags, cta, design)
# =========================
async def generate_caption_and_design_with_vision(
    brief: str,
    main_data_url: str,
    logo_data_url: Optional[str],
    footer_data_url: Optional[str],
) -> dict:
    """
    GPT Vision: given brief + images, produce full JSON with:
    caption, hashtags[], cta, design{}
    """
    # Build the vision-aware content input correctly
    content = [
        {"type": "text", "text": f"Brief: {brief}"},
        {"type": "image_url", "image_url": {"url": main_data_url}},
    ]

    if logo_data_url:
        content.append({"type": "image_url", "image_url": {"url": logo_data_url}})

    if footer_data_url:
        content.append({"type": "image_url", "image_url": {"url": footer_data_url}})
    system_prompt = """
    You are a professional graphic designer and layout engine.
    Your job is to analyze the images (logo, main image, footer) AND the brief,
    and create a visually balanced layout for a 1080×1080 social media post.

    Return STRICT JSON:
    {
    "caption": "...",
    "hashtags": ["#a", "#b"],
    "cta": "...",
    "design": {
        "background_color": "#rrggbb",
        "accent_color": "#rrggbb",
        "font_color": "#rrggbb",
        "font_family": "arial.ttf",
        "text_alignment": "center",

        "layout": {
        "logo":      { "x_pct": ..., "y_pct": ..., "w_pct": ..., "h_pct": ... },
        "main_image":{ "x_pct": ..., "y_pct": ..., "w_pct": ..., "h_pct": ... },
        "caption":   { "x_pct": ..., "y_pct": ..., "wrap_pct": ..., "max_h_pct": ... },
        "footer":    { "x_pct": ..., "y_pct": ..., "w_pct": ..., "h_pct": ... }
        }
    }
    }

    ***RULES***
    - ALL positions & sizes MUST be expressed as percentages (0–100) relative to a 1080×1080 canvas.
    - Spaces between blocks must be visually balanced.
    - Caption should be placed in remaining vertical space between the main image and footer.
    - DO NOT overlap elements. Ensure at least 3–4% vertical separation between blocks.
    - Footer must sit at the very bottom but NOT overlap caption.
    - Logo should be readable and not stretched.
    - Theme MUST match the industry (medical theme → soft blue, clean whites, gentle fonts).
    - DO NOT reuse the example layout — compute a NEW optimized layout for each request.
    - Only return JSON. No markdown.
    """

    try:
        resp = await asyncio.to_thread(
            lambda: client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": content},
                ],
                temperature=0.7,
                max_tokens=800,
            )
        )

        raw = resp.choices[0].message.content.strip()

        # Remove accidental markdown fences
        raw = re.sub(r"^```json|```$", "", raw, flags=re.MULTILINE).strip()

        parsed = json.loads(raw)

        # enforce defaults if missing
        parsed.setdefault("caption", brief)
        parsed.setdefault("hashtags", [])
        parsed.setdefault("cta", "")
        parsed.setdefault("design", {})
        print(parsed)
        return parsed

    except Exception as e:
        print("⚠️ GPT analysis failed; using defaults:", e)
        return {
            "caption": brief,
            "hashtags": [],
            "cta": "",
            "design": {
                "background_color": "#ffffff",
                "accent_color": "#007bff",
                "font_color": "#222222",
                "font_family": "arial.ttf",
                "text_alignment": "center",
                "layout": {
                    "logo": {"x":430,"y":30,"width":220,"height":80},
                    "main_image": {"x":60,"y":140,"width":960,"height":550},
                    "caption": {"x":80,"y":740,"wrap_width":900,"max_height":260},
                    "footer": {"x":0,"y":950,"width":1080,"height":130},
                }
            }
        }

# =====================================================
# ✅ Correct 1080×1080 renderer (percentage-based)
# =====================================================
import textwrap

def pct(val):
    return max(0, min(100, float(val))) / 100.0


def render_post_with_layout(
    base_size,
    design,
    main_img,
    logo_img,
    footer_img,
    caption_text
):
    W, H = base_size
    canvas = Image.new("RGBA", (W, H), design["background_color"])
    draw = ImageDraw.Draw(canvas)
    layout = design["layout"]

    # Helper to place any image block using % layout
    def place(img, key):
        block = layout[key]                 # logo / main_image / footer
        x = int(W * pct(block["x_pct"]))
        y = int(H * pct(block["y_pct"]))
        w = int(W * pct(block["w_pct"]))
        h = int(H * pct(block["h_pct"]))

        img = img.resize((w, h), Image.LANCZOS)
        canvas.alpha_composite(img, (x, y))
        return x, y, w, h

    # Place logo
    if logo_img:
        place(logo_img, "logo")

    # Place main image (needed for caption below)
    main_x, main_y, main_w, main_h = place(main_img, "main_image")

    # Place footer
    if footer_img:
        place(footer_img, "footer")

    # Caption block
    cap = layout["caption"]
    cx = int(W * pct(cap["x_pct"]))
    cy = int(H * pct(cap["y_pct"]))
    wrap_w = int(W * pct(cap["wrap_pct"]))
    max_h = int(H * pct(cap["max_h_pct"]))

    # Auto font size
    for size in range(48, 16, -2):
        try:
            font = ImageFont.truetype(design["font_family"], size)
        except:
            font = ImageFont.load_default()
        lines = textwrap.wrap(caption_text, width=int(wrap_w / (size * 0.6)))
        total_h = len(lines) * (size + 6)
        if total_h <= max_h:
            break

    # Draw wrapped caption
    draw.multiline_text(
        (cx, cy),
        "\n".join(lines),
        font=font,
        fill=design["font_color"],
        align=design["text_alignment"],
    )

    return canvas


# =====================================================
# ✅ Final assembly wrapper (save PNG)
# =====================================================
def assemble_image_1080(
    main_path: Path,
    logo_path: Optional[Path],
    footer_path: Optional[Path],
    caption: str,
    cta: str,              # CTA is appended after caption
    design: dict,
    out_path: Path
):
    # Load images
    def load_img(p):
        return Image.open(p).convert("RGBA") if p and p.exists() else None

    main_img = load_img(main_path)
    logo_img = load_img(logo_path)
    footer_img = load_img(footer_path)

    # Combine caption + CTA
    full_caption = caption.strip()
    if cta:
        full_caption += "\n" + cta.strip()

    # Render final
    final = render_post_with_layout(
        (1080, 1080),
        design,
        main_img,
        logo_img,
        footer_img,
        full_caption
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    final.convert("RGB").save(out_path, "PNG", quality=95)


# =========================
# FastAPI endpoint
# =========================
@app.post("/generate_post")
async def generate_post(
    brief: str = Form(...),
    image: UploadFile = File(...),
    logo: UploadFile = File(...),
    footer: UploadFile = File(...),
):
    # 1) Save uploads
    main_path = save_upload_file(image, UPLOADS_DIR)
    logo_path = save_upload_file(logo, UPLOADS_DIR)
    footer_path = save_upload_file(footer, UPLOADS_DIR)

    main_path_p = Path(main_path)
    logo_path_p = Path(logo_path)
    footer_path_p = Path(footer_path)

    # 2) Encode images for GPT vision
    main_url = file_to_data_url(main_path_p)
    logo_url = file_to_data_url(logo_path_p)
    footer_url = file_to_data_url(footer_path_p)

    # 3) Ask GPT for caption + design
    data = await generate_caption_and_design_with_vision(
        brief=brief,
        main_data_url=main_url,
        logo_data_url=logo_url,
        footer_data_url=footer_url,
    )

    caption: str = data.get("caption", brief)
    hashtags_list = data.get("hashtags", [])
    cta: str = data.get("cta", "")
    design = data.get("design", {})

    # 4) Assemble final image
    out_name = f"{uuid.uuid4().hex}_final.png"
    out_path = OUT_DIR / out_name
    try:
        assemble_image_1080(
            main_path=main_path_p,
            logo_path=logo_path_p,
            footer_path=footer_path_p,
            caption=caption,
            cta=cta,
            design=design,
            out_path=out_path
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Render failed: {e}")

    # 5) Return JSON (no binary stream to terminal)
    return JSONResponse({
        "status": "success",
        "image_url": f"/static/assembled_posts/{out_name}",
        "caption": caption,
        "hashtags": (" ".join(hashtags_list) if isinstance(hashtags_list, list) else str(hashtags_list)),
        "cta": cta,
        "design": design
    })