import os
import uuid
import json
import base64
import asyncio
import shutil
from pathlib import Path
from typing import Optional, List, Tuple

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from PIL import Image, ImageDraw, ImageFont
from openai import OpenAI


# ============================================================
# ENV + DIRECTORIES
# ============================================================

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("❌ Set OPENAI_API_KEY before running.")

client = OpenAI(api_key=OPENAI_API_KEY)

BASE_DIR = Path(__file__).parent.resolve()
STATIC_DIR = BASE_DIR / "static"
UPLOADS_DIR = STATIC_DIR / "uploads"
OUT_DIR = STATIC_DIR / "assembled_posts"

for d in [STATIC_DIR, UPLOADS_DIR, OUT_DIR]:
    d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="AI Design Generator")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ============================================================
# UTIL HELPERS
# ============================================================

def save_upload_file(upload: UploadFile, dest: Path) -> Path:
    name = f"{uuid.uuid4().hex}_{upload.filename}"
    out = dest / name
    with out.open("wb") as f:
        shutil.copyfileobj(upload.file, f)
    return out

def file_to_data_url(path: Path) -> str:
    ext = path.suffix.lower()
    mime = "image/jpeg"
    if ext == ".png": mime = "image/png"
    if ext == ".webp": mime = "image/webp"
    b64 = base64.b64encode(path.read_bytes()).decode()
    return f"data:{mime};base64,{b64}"

def hex_to_rgb(h: str) -> Tuple[int,int,int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i+2],16) for i in (0,2,4))

def pct(x):
    return max(0, min(100, float(x))) / 100.0

def wrap_text(draw, text, font, width):
    words = text.split()
    lines, cur = [], ""

    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w

    if cur:
        lines.append(cur)
    return lines


# ============================================================
# GPT VISION DESIGN GENERATION
# ============================================================

async def generate_caption_and_design(
    brief: str,
    main_url: str,
    logo_url: Optional[str],
    footer_url: Optional[str],
):
    system_prompt = """
You are an elite social media ad designer.
Analyze the images and the text brief.

STRICT rules:
- All layout values MUST be in percentages (%).
- Ensure no overlapping.
- Distribute spacing evenly. But do not leave large gaps. Keep the footer at the very bottom of the frame and should flex to the frame width.
- Make the design aesthetic, modern, and eye-catching. Images and background should blend well.
- The text color in particular must have hues from the footer or logo images. The font color shoud not be just black. Use a font style that matches the industry of the brief.
- Do not provide the exact words from the brief in the caption; rephrase them creatively.

Output STRICT JSON ONLY:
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
      "logo":      {"x_pct":?, "y_pct":?, "w_pct":?, "h_pct":?},
      "main_image":{"x_pct":?, "y_pct":?, "w_pct":?, "h_pct":?},
      "caption":   {"x_pct":?, "y_pct":?, "wrap_pct":?, "max_h_pct":?},
      "footer":    {"x_pct":?, "y_pct":?, "w_pct":?, "h_pct":?}
    }
  }
}
NO MARKDOWN.
"""

    # Build content with new required structure
    user_content = [
        {"type": "input_text", "text": f"BRIEF: {brief}"},
        {"type": "input_image", "image_url": main_url},
    ]

    if logo_url:
        user_content.append({"type": "input_image", "image_url": logo_url})

    if footer_url:
        user_content.append({"type": "input_image", "image_url": footer_url})

    try:
        response = await asyncio.to_thread(
            lambda: client.responses.create(
                model="gpt-4o-mini",
                input=[
                    {"role": "system", "content": [{"type": "input_text", "text": system_prompt}]},
                    {"role": "user", "content": user_content},
                ],
            )
        )

        raw = response.output_text.strip()
        raw = raw.replace("```json", "").replace("```", "").strip()

        parsed = json.loads(raw)
        return parsed

    except Exception as e:
        print("⚠️ GPT failed:", e)
        # minimal fallback layout
        return {
            "caption": brief,
            "hashtags": [],
            "cta": "",
            "design": {
                "background_color": "#e0f7fa",
                "accent_color": "#ff9800",
                "font_color": "#263238",
                "font_family": "arial.ttf",
                "text_alignment": "center",
                "layout": {
                    "logo": {"x_pct": 5, "y_pct": 3, "w_pct": 25, "h_pct": 10},
                    "main_image": {"x_pct": 5, "y_pct": 15, "w_pct": 90, "h_pct": 45},
                    "caption": {"x_pct": 5, "y_pct": 62, "wrap_pct": 90, "max_h_pct": 20},
                    "footer": {"x_pct": 0, "y_pct": 86, "w_pct": 100, "h_pct": 14},
                }
            }
        }


# ============================================================
# CANVAS RENDERER (PILLOW)
# ============================================================

def render_design_1080(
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

    canvas = Image.new("RGBA", (W, H), bg + (255,))
    draw = ImageDraw.Draw(canvas)

    layout = design["layout"]
    font_color = hex_to_rgb(design["font_color"])
    accent = hex_to_rgb(design["accent_color"])
    font_family = design.get("font_family", "arial.ttf")

    # ---- LOAD IMAGES ----
    def load_img(p: Path):
        return Image.open(p).convert("RGBA")

    img_main = load_img(main_path)
    img_logo = load_img(logo_path)
    img_footer = load_img(footer_path)

    # ---- PLACEMENT HELPERS ----
    def place(img, block):
        x = int(W * pct(block["x_pct"]))
        y = int(H * pct(block["y_pct"]))
        w = int(W * pct(block["w_pct"]))
        h = int(H * pct(block["h_pct"]))
        img2 = img.resize((w, h), Image.LANCZOS)
        canvas.alpha_composite(img2, (x, y))
        return x, y, w, h

    # PLACE ELEMENTS
    if "logo" in layout:
        place(img_logo, layout["logo"])

    mx, my, mw, mh = place(img_main, layout["main_image"])

    if "footer" in layout:
        place(img_footer, layout["footer"])

    # ---- CAPTION AREA ----
    cap = layout["caption"]
    cx = int(W * pct(cap["x_pct"]))
    cy = int(H * pct(cap["y_pct"]))
    wrap_w = int(W * pct(cap["wrap_pct"]))
    max_h = int(H * pct(cap["max_h_pct"]))

    # ---- AUTOSIZE FONT ----
    for size in range(48, 14, -2):
        try: font = ImageFont.truetype(font_family, size)
        except: font = ImageFont.load_default()
        lines = wrap_text(draw, caption, font, wrap_w)
        total_h = len(lines) * (size + 6)
        if total_h <= max_h:
            break

    # DRAW CAPTION
    y = cy
    for line in lines:
        tw = draw.textlength(line, font=font)
        tx = cx + (wrap_w - tw)//2
        draw.text((tx, y), line, fill=font_color, font=font)
        y += size + 6

    # ---- CTA ----
    if cta:
        try: cta_font = ImageFont.truetype(font_family, size-6)
        except: cta_font = ImageFont.load_default()
        tw = draw.textlength(cta, font=cta_font)
        tx = cx + (wrap_w - tw)//2
        draw.text((tx, y+10), cta, fill=accent, font=cta_font)

    # ---- SAVE FINAL ----
    canvas.convert("RGB").save(out_path, "PNG", quality=95)



# ============================================================
# FASTAPI ENDPOINT
# ============================================================

@app.post("/generate_post")
async def generate_post(
    brief: str = Form(...),
    image: UploadFile = File(...),
    logo: UploadFile = File(...),
    footer: UploadFile = File(...)
):
    # 1) Save inputs
    main_p = save_upload_file(image, UPLOADS_DIR)
    logo_p = save_upload_file(logo, UPLOADS_DIR)
    footer_p = save_upload_file(footer, UPLOADS_DIR)

    # 2) Convert to data URLs
    main_url = file_to_data_url(main_p)
    logo_url = file_to_data_url(logo_p)
    footer_url = file_to_data_url(footer_p)

    # 3) GPT: Caption + Vision Design
    data = await generate_caption_and_design(
        brief=brief,
        main_url=main_url,
        logo_url=logo_url,
        footer_url=footer_url,
    )

    caption = data.get("caption", brief)
    cta = data.get("cta", "")
    design = data.get("design", {})

    # 4) Render final image
    out_name = f"{uuid.uuid4().hex}_final.png"
    out_path = OUT_DIR / out_name

    try:
        render_design_1080(
            main_path=main_p,
            logo_path=logo_p,
            footer_path=footer_p,
            caption=caption,
            cta=cta,
            design=design,
            out_path=out_path,
        )
    except Exception as e:
        raise HTTPException(500, f"Render failed: {e}")

    # 5) Return JSON
    return {
        "status": "success",
        "image_url": f"/static/assembled_posts/{out_name}",
        "caption": caption,
        "cta": cta,
        "hashtags": " ".join(data.get("hashtags", [])),
        "design": design,
    }
