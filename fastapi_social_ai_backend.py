"""
FastAPI Social Media Content Backend (single-file)

How this file is organized:
- FastAPI app with two routers:
    - POST /generate_post  -> receives brief (form), optional image file, generate_image flag
    - POST /stock_image    -> upload stock image(s)
    - DELETE /stock_image/{filename} -> delete stock image
- Services implemented inline:
    - storage helpers (save/delete)
    - openai helpers (generate_text, generate_image)
    - image assembly using Pillow (assemble for Facebook & Instagram)

Setup & Run (local):
1. Create venv: python -m venv venv
2. Activate: source venv/bin/activate  (Linux/macOS) or venv\\Scripts\\activate (Windows)
3. Install deps:
   pip install fastapi uvicorn python-multipart openai pillow python-dotenv aiofiles

4. Set env var (or create .env):
   export OPENAI_API_KEY="sk-..."
   (on Windows use set)

5. Create folders (the app will create them on first run if missing):
   ./static/stock_images
   ./static/generated_images
   ./static/assembled_posts

6. Run:
   uvicorn fastapi_social_ai_backend:app --reload

Notes:
- The example uses the OpenAI python package. Depending on the version you have, function names might vary. Update accordingly.
- This is meant for local/demo usage only. For production, switch static storage to S3 or similar and add authentication.

"""

import os
import io
import shutil
from html2image import Html2Image
import uuid
from typing import Optional, List
from pathlib import Path
from dotenv import load_dotenv

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, status
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from PIL import Image, ImageDraw, ImageFont


import openai
import base64
import asyncio
from openai import OpenAI
import numpy as np
import json

# Load .env if present
load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_API_KEY = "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"
# print(OPENAI_API_KEY)
if not OPENAI_API_KEY:
    print("WARNING: OPENAI_API_KEY not set. Set environment variable before calling OpenAI endpoints.")
else:
    openai.api_key = OPENAI_API_KEY

BASE_DIR = Path(__file__).parent.resolve()
STATIC_DIR = BASE_DIR / "static"
STOCK_DIR = STATIC_DIR / "stock_images"
GENERATED_DIR = STATIC_DIR / "generated_images"
ASSEMBLED_DIR = STATIC_DIR / "assembled_posts"

# Ensure directories exist
for d in (STATIC_DIR, STOCK_DIR, GENERATED_DIR, ASSEMBLED_DIR):
    d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Creative Backend - FastAPI Demo")

# CORS - adjust origins as needed for demo
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Mount static to serve files for download
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ----------------------
# Storage helpers
# ----------------------

def save_upload_file(upload_file: UploadFile, dest_folder: Path) -> str:
    """Save an UploadFile to dest_folder and return relative path (from static)."""
    filename = f"{uuid.uuid4().hex}_{upload_file.filename}"
    dest = dest_folder / filename
    with dest.open("wb") as buffer:
        shutil.copyfileobj(upload_file.file, buffer)
    print("file created and saved",filename)
    return filename


def delete_stock_image(filename: str) -> bool:
    path = STOCK_DIR / filename
    if not path.exists():
        return False
    path.unlink()
    return True

# ----------------------
# OpenAI helpers
# ----------------------
"""
FastAPI Social Media Content Backend (single-file)

How this file is organized:
- FastAPI app with two routers:
    - POST /generate_post  -> receives brief (form), optional image file, generate_image flag
    - POST /stock_image    -> upload stock image(s)
    - DELETE /stock_image/{filename} -> delete stock image
- Services implemented inline:
    - storage helpers (save/delete)
    - openai helpers (generate_text, generate_image)
    - image assembly using Pillow (assemble for Facebook & Instagram)

Setup & Run (local):
1. Create venv: python -m venv venv
2. Activate: source venv/bin/activate  (Linux/macOS) or venv\\Scripts\\activate (Windows)
3. Install deps:
   pip install fastapi uvicorn python-multipart openai pillow python-dotenv aiofiles

4. Set env var (or create .env):
   export OPENAI_API_KEY="sk-..."
   (on Windows use set)

5. Create folders (the app will create them on first run if missing):
   ./static/stock_images
   ./static/generated_images
   ./static/assembled_posts

6. Run:
   uvicorn fastapi_social_ai_backend:app --reload

Notes:
- The example uses the OpenAI python package. Depending on the version you have, function names might vary. Update accordingly.
- This is meant for local/demo usage only. For production, switch static storage to S3 or similar and add authentication.

"""

import os
import io
import shutil
import uuid
from typing import Optional, List
from pathlib import Path
from dotenv import load_dotenv

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, status
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from PIL import Image, ImageDraw, ImageFont

import openai
import base64
import asyncio
from openai import OpenAI
import numpy as np

# Load .env if present
load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_API_KEY = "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"
print(OPENAI_API_KEY)
if not OPENAI_API_KEY:
    print("WARNING: OPENAI_API_KEY not set. Set environment variable before calling OpenAI endpoints.")
else:
    openai.api_key = OPENAI_API_KEY

BASE_DIR = Path(__file__).parent.resolve()
STATIC_DIR = BASE_DIR / "static"
STOCK_DIR = STATIC_DIR / "stock_images"
GENERATED_DIR = STATIC_DIR / "generated_images"
ASSEMBLED_DIR = STATIC_DIR / "assembled_posts"

# Ensure directories exist
for d in (STATIC_DIR, STOCK_DIR, GENERATED_DIR, ASSEMBLED_DIR):
    d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Creative Backend - FastAPI Demo")

# CORS - adjust origins as needed for demo
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Mount static to serve files for download
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ----------------------
# Storage helpers
# ----------------------

def save_upload_file(upload_file: UploadFile, dest_folder: Path) -> str:
    """Save an UploadFile to dest_folder and return relative path (from static)."""
    filename = f"{uuid.uuid4().hex}_{upload_file.filename}"
    dest = dest_folder / filename
    with dest.open("wb") as buffer:
        shutil.copyfileobj(upload_file.file, buffer)
    print("file created and saved",filename)
    return filename


def delete_stock_image(filename: str) -> bool:
    path = STOCK_DIR / filename
    if not path.exists():
        return False
    path.unlink()
    return True

# ----------------------
# OpenAI helpers
# ----------------------
# async def generate_text_with_openai(brief: str, attachments: Optional[List[str]] = None) -> dict:
#     """
#     Generate caption/content using OpenAI Chat Completion.
#     Returns dict with 'caption', 'hashtags', and 'cta'.
#     """
#     if OPENAI_API_KEY is None:
#         raise HTTPException(status_code=500, detail="OpenAI API key not configured")

#     attachment_note = ""
#     if attachments:
#         attachment_note = " The user uploaded images named: " + ", ".join(attachments) + "."

#     prompt = (
#         "You are an AI assistant expert in social media marketing.\n"
#         f"Create an engaging caption (one paragraph), 6-10 relevant hashtags, "
#         f"and a short 1-line call-to-action for this brief: {brief}."
#         + attachment_note
#         + "\nReturn the result strictly as valid JSON with three keys: caption, hashtags, and cta."
#     )

#     try:
#         from openai import OpenAI
#         import json, re

#         client = OpenAI(api_key=OPENAI_API_KEY)
#         resp = await asyncio.to_thread(
#             lambda: client.chat.completions.create(
#                 model="gpt-4o-mini",
#                 messages=[{"role": "user", "content": prompt}],
#                 max_tokens=300,
#                 temperature=0.8,
#             )
#         )

#         raw_content = resp.choices[0].message.content.strip()
#         print("🔹 OpenAI raw message:", raw_content)

#         # ✅ Remove Markdown code block formatting if present
#         json_str = re.sub(r"^```(?:json)?|```$", "", raw_content.strip(), flags=re.MULTILINE).strip()

#         # ✅ Parse the cleaned JSON
#         parsed = json.loads(json_str)

#         return {
#             "caption": parsed.get("caption", "").strip(),
#             "hashtags": parsed.get("hashtags", []),
#             "cta": parsed.get("cta", "").strip(),
#         }

#     except json.JSONDecodeError:
#         print("⚠️ JSON decode failed, returning raw content.")
#         return {"caption": raw_content, "hashtags": [], "cta": ""}

#     except Exception as e:
#         raise HTTPException(status_code=502, detail=f"OpenAI text generation failed: {e}")

async def generate_text_with_openai(brief: str, image_url: str, logo_url: str, footer_url: str) -> dict:
    """
    Generate caption, hashtags, CTA, and HTML layout via GPT.
    """
    if OPENAI_API_KEY is None:
        raise HTTPException(status_code=500, detail="OpenAI API key not configured")

    from openai import OpenAI
    import json

    client = OpenAI(api_key=OPENAI_API_KEY)

    prompt = f"""
    You are an expert in modern social media ad design.

    Given the following inputs, create:
    1. A JSON with keys: "caption", "hashtags", "cta".
    2. A professional 1080x1080 HTML layout that visually incorporates:
       - Main image: {image_url}
       - Logo: {logo_url}
       - Footer: {footer_url}
       - Text (caption + CTA) styled with modern fonts, color contrast, and balanced spacing.
       - Use inline CSS, no external links or scripts.
       - Center the main image, position logo prominently, footer at bottom.
       - Ensure responsive scaling and wrapping for long captions.

    Return your answer strictly as JSON with keys:
    {{
      "caption": "...",
      "hashtags": ["#tag1", "#tag2"],
      "cta": "...",
      "html": "<html>...</html>"
    }}
    """

    try:
        resp = await asyncio.to_thread(
            lambda: client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1000,
                temperature=0.8,
            )
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"OpenAI text generation failed: {e}")

    text = resp.choices[0].message.content.strip()

    # Parse JSON response
    try:
        parsed = json.loads(text.replace("```json", "").replace("```", "").strip())
        return parsed
    except Exception:
        raise HTTPException(status_code=500, detail=f"Failed to parse GPT JSON: {text[:300]}")


# COMPLETE OPEN AI FUNCTION WITH HTML OUTPUT





async def generate_dynamic_html(brief: str, image_url: str, logo_url: str, footer_url: str) -> str:
    """
    Ask GPT to design a styled HTML ad post (1080x1080) based on the brief and assets.
    """
    from openai import OpenAI
    client = OpenAI(api_key=OPENAI_API_KEY)

    prompt = f"""
You are an expert brand designer and front-end developer.
Create a visually appealing HTML + CSS layout for a social media ad (1080x1080).
Use the following assets:
- Main image: {image_url}
- Logo: {logo_url}
- Footer: {footer_url}

The ad is for: "{brief}"

Rules:
- Design must reflect the theme (medical, real estate, education, industrial, etc.) naturally.
- Use matching colors, fonts, and background gradients.
- Use <style> in the <head>, no external CSS.
- Include elements: logo (top), main image, caption, CTA button, and footer.
- Use responsive font sizes and modern styles.
- Keep it clean and readable.

Return **only valid HTML code**, no explanations.
"""

    resp = await asyncio.to_thread(
        lambda: client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.9,
            max_tokens=1000,
        )
    )

    html_content = resp.choices[0].message.content.strip()
    return html_content

async def generate_image_with_openai(prompt: str, size: str = "1024x1024") -> str:
    """
    Generate an image via OpenAI's latest Responses API.
    Returns filename saved in GENERATED_DIR.
    """
    if not OPENAI_API_KEY:
        raise HTTPException(status_code=500, detail="OpenAI API key not configured")

    client = OpenAI(api_key=OPENAI_API_KEY)

    try:
        # 🧠 Use new unified "responses" API
        response = await asyncio.to_thread(
            lambda: client.responses.create(
                model="gpt-4o-mini",  # lightweight model that supports image generation
                input=f"Generate an image ({size}) for: {prompt}",
                tools=[{"type": "image_generation"}],
            )
        )

        # Extract image base64 data from the structured response
        image_base64 = None
        for output in response.output:
            if output.type == "image_generation_call":
                image_base64 = output.result
                break

        if not image_base64:
            raise Exception("No image data returned from OpenAI API")

        # Decode and save locally
        binary = base64.b64decode(image_base64)
        filename = f"{uuid.uuid4().hex}_generated.png"
        path = GENERATED_DIR / filename
        with open(path, "wb") as f:
            f.write(binary)

        return filename

    except Exception as e:
        raise HTTPException(status_code=502, detail=f"OpenAI image generation failed: {e}")

# ----------------------
# Image assembly helpers
# ----------------------


def render_html_to_image(html_content: str, output_name: str) -> str:
    """Render HTML content into 1080x1080 PNG."""
    import uuid
    filename = f"{uuid.uuid4().hex}_{output_name}.png"
    output_path = ASSEMBLED_DIR / filename

    hti = Html2Image(output_path=str(ASSEMBLED_DIR))
    # You can set browser explicitly if needed:
    # hti.browser_path = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

    hti.screenshot(html_str=html_content, save_as=filename, size=(1080, 1080))
    return filename

def fit_and_center(src_img: Image.Image, target_size: tuple) -> Image.Image:
    """Resize and crop/pad image to target_size while keeping aspect ratio and centering."""
    target_w, target_h = target_size
    src_w, src_h = src_img.size

    # Determine scale and resize
    src_ratio = src_w / src_h
    target_ratio = target_w / target_h

    if src_ratio > target_ratio:
        # source is wider, fit to height
        new_h = target_h
        new_w = int(src_ratio * new_h)
    else:
        # source taller or equal, fit to width
        new_w = target_w
        new_h = int(new_w / src_ratio)

    img = src_img.resize((new_w, new_h), Image.LANCZOS)

    # crop to target
    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    right = left + target_w
    bottom = top + target_h

    img = img.crop((left, top, right, bottom))
    return img


from PIL import Image, ImageDraw, ImageFont

def overlay_caption(base_img: Image.Image, caption: str, position: str = "auto") -> Image.Image:
    """
    Advanced overlay with gradient, adaptive color, and smart positioning.
    """
    img = base_img.convert("RGBA")
    w, h = img.size

    # Choose font
    font_path = "assets/fonts/Montserrat-Bold.ttf" if os.path.exists("assets/fonts/Montserrat-Bold.ttf") else None
    font_size = max(24, w // 22)
    font = ImageFont.truetype(font_path or "arial.ttf", font_size)

    # Create drawing context
    draw = ImageDraw.Draw(img)

    # --- Determine caption color based on background brightness ---
    # Sample background region (bottom strip)
    bg_region = np.array(img.crop((0, int(h*0.75), w, h)))
    avg_brightness = np.mean(bg_region[..., :3])
    fill_color = (255, 255, 255) if avg_brightness < 128 else (20, 20, 20)

    # --- Wrap text to fit width ---
    def wrap_text(text, font, max_width):
        words, lines, line = text.split(), [], ""
        for word in words:
            test = (line + " " + word).strip()
            if draw.textlength(test, font=font) <= max_width:
                line = test
            else:
                lines.append(line)
                line = word
        lines.append(line)
        return lines

    lines = wrap_text(caption, font, w * 0.9)
    line_height = font.getbbox("Ay")[3]
    text_block_height = len(lines) * line_height + 30

    # --- Choose placement (auto, top, middle, bottom) ---
    if position == "auto":
        position = "bottom" if avg_brightness < 150 else "top"
    y_base = {
        "top": 30,
        "middle": (h - text_block_height) // 2,
        "bottom": h - text_block_height - 30,
    }[position]

    # --- Add gradient overlay behind text ---
    gradient = Image.new("L", (1, text_block_height), color=0)
    for y in range(text_block_height):
        gradient.putpixel((0, y), int(255 * (y / text_block_height)))
    alpha = gradient.resize((w, text_block_height))
    black_layer = Image.new("RGBA", (w, text_block_height), (0, 0, 0, 180))
    black_layer.putalpha(alpha)
    img.paste(black_layer, (0, y_base), black_layer)

    # --- Draw text with shadow ---
    y = y_base + 10
    for line in lines:
        text_w = draw.textlength(line, font=font)
        x = (w - text_w) // 2
        shadow_offset = 2
        # Shadow
        draw.text((x + shadow_offset, y + shadow_offset), line, font=font, fill=(0, 0, 0, 128))
        # Main text
        draw.text((x, y), line, font=font, fill=fill_color)
        y += line_height

    return img

import base64
from pathlib import Path
import mimetypes
from pathlib import Path
import base64

def embed_image_html(html: str, static_dir: Path) -> str:
    """
    Convert <img src="/static/..."> paths into embedded base64 data URIs.
    This ensures local previews (e.g., in VS Code or browser) display correctly.
    """
    import re

    def replace_src(match):
        src_path = match.group(1)
        if src_path.startswith("/static/"):
            file_path = static_dir / src_path.replace("/static/", "")
            if file_path.exists():
                mime = "image/jpeg" if file_path.suffix.lower() in [".jpg", ".jpeg"] else "image/png"
                with open(file_path, "rb") as f:
                    b64_data = base64.b64encode(f.read()).decode()
                return f'src="data:{mime};base64,{b64_data}"'
        return match.group(0)

    # Replace all <img src="..."> occurrences
    html_embedded = re.sub(r'src="([^"]+)"', replace_src, html)
    return html_embedded


import textwrap
from PIL import Image, ImageDraw, ImageFont

def pct(val):
    # safely convert pct → 0..1 float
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

    # Helper to place any image block
    def place(img, key):
        block = layout[key]  # ✅ these keys are logo/main_image/footer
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

    # Place main image
    main_x, main_y, main_w, main_h = place(main_img, "main_image")

    # Place footer
    if footer_img:
        place(footer_img, "footer")

    # Caption text block
    cap = layout["caption"]
    cx = int(W * pct(cap["x_pct"]))
    cy = int(H * pct(cap["y_pct"]))
    wrap_w = int(W * pct(cap["wrap_pct"]))
    max_h = int(H * pct(cap["max_h_pct"]))

    # Auto font size
    for size in range(48, 16, -2):
        font = ImageFont.truetype(design["font_family"], size)
        lines = textwrap.wrap(caption_text, width=int(wrap_w / (size * 0.6)))
        total_height = len(lines) * (size + 6)

        if total_height <= max_h:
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


def assemble_for_platform(
    image_filename: str,
    caption: str,
    platform: str = "instagram",
    logo_filename: Optional[str] = None,
    footer_filename: Optional[str] = None,
) -> str:
    """
    Assembles final 1080x1080 (Instagram) or 1200x628 (Facebook) post with:
    - Proper layout (no overlap)
    - Auto-resized image + text
    - Prominent logo + footer
    """

    from PIL import Image, ImageDraw, ImageFont
    import textwrap, uuid

    # --- Frame dimensions ---
    if platform.lower() == "facebook":
        size = (1200, 628)
    else:
        size = (1080, 1080)
    W, H = size

    # Base canvas
    base = Image.new("RGBA", size, (250, 250, 250, 255))

    # --- Load assets safely ---
    def safe_load(path):
        return Image.open(path).convert("RGBA") if path and Path(path).exists() else None

    # Search for main image
    possible_paths = [STOCK_DIR / image_filename, GENERATED_DIR / image_filename]
    src_path = next((p for p in possible_paths if p.exists()), None)
    if not src_path:
        raise HTTPException(status_code=404, detail="Source image not found")

    img = Image.open(src_path).convert("RGBA")

    logo = safe_load(STOCK_DIR / logo_filename) if logo_filename else None
    footer = safe_load(STOCK_DIR / footer_filename) if footer_filename else None

    draw = ImageDraw.Draw(base)

    # --- Place logo (top-left) ---
    top_margin = int(H * 0.05)
    if logo:
        max_logo_w = int(W * 0.2)
        ratio = logo.width / logo.height
        logo = logo.resize((max_logo_w, int(max_logo_w / ratio)), Image.LANCZOS)
        base.alpha_composite(logo, (int(W * 0.05), top_margin))
        top_margin += logo.height + int(H * 0.03)

    # --- Place footer (bottom) ---
    footer_h = 0
    if footer:
        ratio = footer.width / footer.height
        footer_h = int(H * 0.12)
        footer = footer.resize((W, int(W / ratio)), Image.LANCZOS)
        footer_y = H - footer.height
        base.alpha_composite(footer, (0, footer_y))

    # --- Compute available vertical space ---
    available_h = H - top_margin - footer_h - int(H * 0.08)

    # --- Dynamically size image ---
    img_target_h = int(available_h * 0.5)
    img_ratio = img.width / img.height
    img_target_w = min(int(img_target_h * img_ratio), int(W * 0.9))
    img = img.resize((img_target_w, img_target_h), Image.LANCZOS)
    img_x = (W - img_target_w) // 2
    img_y = top_margin
    base.alpha_composite(img, (img_x, img_y))

    # --- Text area ---
    text_y_start = img_y + img_target_h + int(H * 0.03)
    text_max_height = (H - footer_h) - text_y_start - int(H * 0.03)
    text_width = int(W * 0.85)
    text_x = int(W * 0.075)

    # --- Auto-fit font size ---
    def fit_font_size(text, max_width, max_height):
        for size in range(int(H * 0.06), int(H * 0.025), -2):  # try decreasing sizes
            try:
                font = ImageFont.truetype("assets/fonts/Montserrat-SemiBold.ttf", size=size)
            except:
                font = ImageFont.truetype("arial.ttf", size=size)
            lines = textwrap.wrap(text, width=int(max_width / (size * 0.6)))
            text_h = len(lines) * (size + 6)
            if text_h <= max_height:
                return font, "\n".join(lines)
        return font, "\n".join(lines)  # fallback smallest

    font, wrapped_text = fit_font_size(caption, text_width, text_max_height)

    # --- Optional subtle gradient behind text ---
    grad = Image.new("RGBA", (text_width, text_max_height), (255, 255, 255, 0))
    grad_draw = ImageDraw.Draw(grad)
    for y in range(text_max_height):
        alpha = int(100 * (1 - y / text_max_height))
        grad_draw.line([(0, y), (text_width, y)], fill=(255, 255, 255, alpha))
    base.alpha_composite(grad, (text_x - 10, text_y_start - 10))

    # --- Draw text ---
    draw.multiline_text(
        (text_x, text_y_start),
        wrapped_text,
        fill=(30, 30, 30),
        font=font,
        spacing=8,
        align="left",
    )

    # --- Save final image ---
    out_fname = f"{platform}_{uuid.uuid4().hex}.png"
    out_path = ASSEMBLED_DIR / out_fname
    base.convert("RGB").save(out_path, "PNG", quality=95)

    return out_fname

# ----------------------
# API Endpoints
# ----------------------

@app.post("/generate_post")
async def generate_post(
    brief: str = Form(...),
    image: UploadFile = File(...),
    logo: UploadFile = File(...),
    footer: UploadFile = File(...),
):
    # Save files using your existing helper
    main_filename = save_upload_file(image, STOCK_DIR)
    logo_filename = save_upload_file(logo, STOCK_DIR)
    footer_filename = save_upload_file(footer, STOCK_DIR)

    image_url = f"/static/stock_images/{main_filename}"
    logo_url = f"/static/stock_images/{logo_filename}"
    footer_url = f"/static/stock_images/{footer_filename}"

    # Generate themed HTML
    html_content = await generate_dynamic_html(brief, image_url, logo_url, footer_url)

    # 🩵 Fix link resolution for local preview
    html_final = embed_image_html(html_content, Path("static"))

    # Save to file
    output_file = Path("output_ads") / "ad_dynamic.html"
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(html_final, encoding="utf-8")

    return {
        "status": "ok",
        "html_preview": str(output_file),
        "message": "HTML saved with embedded images for local preview",
    }




@app.post("/stock_image")
async def upload_stock_images(files: List[UploadFile] = File(...)):
    saved = []
    for f in files:
        if f.content_type not in ("image/jpeg", "image/png", "image/webp"):
            continue
        fn = save_upload_file(f, STOCK_DIR)
        saved.append({"filename": fn, "url": f"/static/stock_images/{fn}"})
    return {"saved": saved}


@app.delete("/stock_image/{filename}")
async def delete_stock(filename: str):
    ok = delete_stock_image(filename)
    if not ok:
        raise HTTPException(status_code=404, detail="file not found")
    return {"deleted": filename}


@app.get("/stock_list")
async def list_stock():
    files = []
    for p in sorted(STOCK_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.is_file():
            files.append({"filename": p.name, "url": f"/static/stock_images/{p.name}"})
    return {"stock": files}


# health
@app.get("/ping")
async def ping():
    return {"ping": "pong"}

async def generate_image_with_openai(prompt: str, size: str = "1024x1024") -> str:
    """
    Generate an image via OpenAI's latest Responses API.
    Returns filename saved in GENERATED_DIR.
    """
    if not OPENAI_API_KEY:
        raise HTTPException(status_code=500, detail="OpenAI API key not configured")

    client = OpenAI(api_key=OPENAI_API_KEY)

    try:
        # 🧠 Use new unified "responses" API
        response = await asyncio.to_thread(
            lambda: client.responses.create(
                model="gpt-4o-mini",  # lightweight model that supports image generation
                input=f"Generate an image ({size}) for: {prompt}",
                tools=[{"type": "image_generation"}],
            )
        )

        # Extract image base64 data from the structured response
        image_base64 = None
        for output in response.output:
            if output.type == "image_generation_call":
                image_base64 = output.result
                break

        if not image_base64:
            raise Exception("No image data returned from OpenAI API")

        # Decode and save locally
        binary = base64.b64decode(image_base64)
        filename = f"{uuid.uuid4().hex}_generated.png"
        path = GENERATED_DIR / filename
        with open(path, "wb") as f:
            f.write(binary)

        return filename

    except Exception as e:
        raise HTTPException(status_code=502, detail=f"OpenAI image generation failed: {e}")

# ----------------------
# Image assembly helpers
# ----------------------

def fit_and_center(src_img: Image.Image, target_size: tuple) -> Image.Image:
    """Resize and crop/pad image to target_size while keeping aspect ratio and centering."""
    target_w, target_h = target_size
    src_w, src_h = src_img.size

    # Determine scale and resize
    src_ratio = src_w / src_h
    target_ratio = target_w / target_h

    if src_ratio > target_ratio:
        # source is wider, fit to height
        new_h = target_h
        new_w = int(src_ratio * new_h)
    else:
        # source taller or equal, fit to width
        new_w = target_w
        new_h = int(new_w / src_ratio)

    img = src_img.resize((new_w, new_h), Image.LANCZOS)

    # crop to target
    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    right = left + target_w
    bottom = top + target_h

    img = img.crop((left, top, right, bottom))
    return img


from PIL import Image, ImageDraw, ImageFont

def overlay_caption(base_img: Image.Image, caption: str, position: str = "auto") -> Image.Image:
    """
    Advanced overlay with gradient, adaptive color, and smart positioning.
    """
    img = base_img.convert("RGBA")
    w, h = img.size

    # Choose font
    font_path = "assets/fonts/Montserrat-Bold.ttf" if os.path.exists("assets/fonts/Montserrat-Bold.ttf") else None
    font_size = max(24, w // 22)
    font = ImageFont.truetype(font_path or "arial.ttf", font_size)

    # Create drawing context
    draw = ImageDraw.Draw(img)

    # --- Determine caption color based on background brightness ---
    # Sample background region (bottom strip)
    bg_region = np.array(img.crop((0, int(h*0.75), w, h)))
    avg_brightness = np.mean(bg_region[..., :3])
    fill_color = (255, 255, 255) if avg_brightness < 128 else (20, 20, 20)

    # --- Wrap text to fit width ---
    def wrap_text(text, font, max_width):
        words, lines, line = text.split(), [], ""
        for word in words:
            test = (line + " " + word).strip()
            if draw.textlength(test, font=font) <= max_width:
                line = test
            else:
                lines.append(line)
                line = word
        lines.append(line)
        return lines

    lines = wrap_text(caption, font, w * 0.9)
    line_height = font.getbbox("Ay")[3]
    text_block_height = len(lines) * line_height + 30

    # --- Choose placement (auto, top, middle, bottom) ---
    if position == "auto":
        position = "bottom" if avg_brightness < 150 else "top"
    y_base = {
        "top": 30,
        "middle": (h - text_block_height) // 2,
        "bottom": h - text_block_height - 30,
    }[position]

    # --- Add gradient overlay behind text ---
    gradient = Image.new("L", (1, text_block_height), color=0)
    for y in range(text_block_height):
        gradient.putpixel((0, y), int(255 * (y / text_block_height)))
    alpha = gradient.resize((w, text_block_height))
    black_layer = Image.new("RGBA", (w, text_block_height), (0, 0, 0, 180))
    black_layer.putalpha(alpha)
    img.paste(black_layer, (0, y_base), black_layer)

    # --- Draw text with shadow ---
    y = y_base + 10
    for line in lines:
        text_w = draw.textlength(line, font=font)
        x = (w - text_w) // 2
        shadow_offset = 2
        # Shadow
        draw.text((x + shadow_offset, y + shadow_offset), line, font=font, fill=(0, 0, 0, 128))
        # Main text
        draw.text((x, y), line, font=font, fill=fill_color)
        y += line_height

    return img


def assemble_for_platform(
    image_filename: str,
    caption: str,
    platform: str = "instagram",
    logo_filename: Optional[str] = None,
    footer_filename: Optional[str] = None,
) -> str:
    """
    Assembles final 1080x1080 (Instagram) or 1200x628 (Facebook) post with:
    - Proper layout (no overlap)
    - Auto-resized image + text
    - Prominent logo + footer
    """

    from PIL import Image, ImageDraw, ImageFont
    import textwrap, uuid

    # --- Frame dimensions ---
    if platform.lower() == "facebook":
        size = (1200, 628)
    else:
        size = (1080, 1080)
    W, H = size

    # Base canvas
    base = Image.new("RGBA", size, (250, 250, 250, 255))

    # --- Load assets safely ---
    def safe_load(path):
        return Image.open(path).convert("RGBA") if path and Path(path).exists() else None

    # Search for main image
    possible_paths = [STOCK_DIR / image_filename, GENERATED_DIR / image_filename]
    src_path = next((p for p in possible_paths if p.exists()), None)
    if not src_path:
        raise HTTPException(status_code=404, detail="Source image not found")

    img = Image.open(src_path).convert("RGBA")

    logo = safe_load(STOCK_DIR / logo_filename) if logo_filename else None
    footer = safe_load(STOCK_DIR / footer_filename) if footer_filename else None

    draw = ImageDraw.Draw(base)

    # --- Place logo (top-left) ---
    top_margin = int(H * 0.05)
    if logo:
        max_logo_w = int(W * 0.2)
        ratio = logo.width / logo.height
        logo = logo.resize((max_logo_w, int(max_logo_w / ratio)), Image.LANCZOS)
        base.alpha_composite(logo, (int(W * 0.05), top_margin))
        top_margin += logo.height + int(H * 0.03)

    # --- Place footer (bottom) ---
    footer_h = 0
    if footer:
        ratio = footer.width / footer.height
        footer_h = int(H * 0.12)
        footer = footer.resize((W, int(W / ratio)), Image.LANCZOS)
        footer_y = H - footer.height
        base.alpha_composite(footer, (0, footer_y))

    # --- Compute available vertical space ---
    available_h = H - top_margin - footer_h - int(H * 0.08)

    # --- Dynamically size image ---
    img_target_h = int(available_h * 0.5)
    img_ratio = img.width / img.height
    img_target_w = min(int(img_target_h * img_ratio), int(W * 0.9))
    img = img.resize((img_target_w, img_target_h), Image.LANCZOS)
    img_x = (W - img_target_w) // 2
    img_y = top_margin
    base.alpha_composite(img, (img_x, img_y))

    # --- Text area ---
    text_y_start = img_y + img_target_h + int(H * 0.03)
    text_max_height = (H - footer_h) - text_y_start - int(H * 0.03)
    text_width = int(W * 0.85)
    text_x = int(W * 0.075)

    # --- Auto-fit font size ---
    def fit_font_size(text, max_width, max_height):
        for size in range(int(H * 0.06), int(H * 0.025), -2):  # try decreasing sizes
            try:
                font = ImageFont.truetype("assets/fonts/Montserrat-SemiBold.ttf", size=size)
            except:
                font = ImageFont.truetype("arial.ttf", size=size)
            lines = textwrap.wrap(text, width=int(max_width / (size * 0.6)))
            text_h = len(lines) * (size + 6)
            if text_h <= max_height:
                return font, "\n".join(lines)
        return font, "\n".join(lines)  # fallback smallest

    font, wrapped_text = fit_font_size(caption, text_width, text_max_height)

    # --- Optional subtle gradient behind text ---
    grad = Image.new("RGBA", (text_width, text_max_height), (255, 255, 255, 0))
    grad_draw = ImageDraw.Draw(grad)
    for y in range(text_max_height):
        alpha = int(100 * (1 - y / text_max_height))
        grad_draw.line([(0, y), (text_width, y)], fill=(255, 255, 255, alpha))
    base.alpha_composite(grad, (text_x - 10, text_y_start - 10))

    # --- Draw text ---
    draw.multiline_text(
        (text_x, text_y_start),
        wrapped_text,
        fill=(30, 30, 30),
        font=font,
        spacing=8,
        align="left",
    )

    # --- Save final image ---
    out_fname = f"{platform}_{uuid.uuid4().hex}.png"
    out_path = ASSEMBLED_DIR / out_fname
    base.convert("RGB").save(out_path, "PNG", quality=95)

    return out_fname

# ----------------------
# API Endpoints
# ----------------------

@app.post("/generate_post")
async def generate_post(
    brief: str = Form(...),
    generate_image: Optional[bool] = Form(False),
    image: Optional[UploadFile] = File(None),
    use_stock: Optional[bool] = Form(True),
    logo: Optional[UploadFile] = File(None),
    footer: Optional[UploadFile] = File(None),
):
    """
    Main endpoint to generate social posts.
    - brief: textual brief (required)
    - generate_image: if true, generate new image via OpenAI
    - image: optional uploaded main image to be saved as stock and used
    - logo: optional uploaded logo to overlay on post
    - footer: optional uploaded footer banner (contact info etc.)
    """
    # ----------------------------
    # 1️⃣ Save uploaded images
    # ----------------------------
    uploaded_filename = None
    logo_filename = None
    footer_filename = None

    # Save main image
    if image is not None:
        if image.content_type not in ("image/jpeg", "image/png", "image/webp"):
            raise HTTPException(status_code=400, detail="Unsupported image type")
        uploaded_filename = save_upload_file(image, STOCK_DIR)

    # Save logo if provided
    if logo is not None:
        if logo.content_type not in ("image/jpeg", "image/png", "image/webp"):
            raise HTTPException(status_code=400, detail="Unsupported logo type")
        logo_filename = save_upload_file(logo, STOCK_DIR)

    # Save footer if provided
    if footer is not None:
        if footer.content_type not in ("image/jpeg", "image/png", "image/webp"):
            raise HTTPException(status_code=400, detail="Unsupported footer type")
        footer_filename = save_upload_file(footer, STOCK_DIR)

    # ----------------------------
    # 2️⃣ Generate caption text
    # ----------------------------
    attachments = [uploaded_filename] if uploaded_filename else None
    caption_text = await generate_text_with_openai(brief, attachments)

    # ----------------------------
    # 3️⃣ Decide which base image to use
    # ----------------------------
    final_image_filename = None
    if generate_image:
        img_prompt = (
            f"Create a high-quality, brandable social media background image for: {brief}. "
            "Minimal text, leave space for overlay."
        )
        gen_filename = await generate_image_with_openai(img_prompt, size="1024x1024")
        final_image_filename = gen_filename
    else:
        if use_stock and uploaded_filename:
            final_image_filename = uploaded_filename
        else:
            stock_list = list(STOCK_DIR.iterdir())
            if len(stock_list) == 0:
                raise HTTPException(
                    status_code=400,
                    detail="No stock images available; either upload one or set generate_image=true",
                )
            stock_list_sorted = sorted(stock_list, key=lambda p: p.stat().st_mtime, reverse=True)
            final_image_filename = stock_list_sorted[0].name

    # ----------------------------
    # 4️⃣ Assemble final platform posts
    # ----------------------------
    fb_fname = assemble_for_platform(
        final_image_filename,
        caption_text,
        platform="facebook",
        logo_filename=logo_filename,
        footer_filename=footer_filename,
    )

    ig_fname = assemble_for_platform(
        final_image_filename,
        caption_text,
        platform="instagram",
        logo_filename=logo_filename,
        footer_filename=footer_filename,
    )

    fb_url = f"/static/assembled_posts/{fb_fname}"
    ig_url = f"/static/assembled_posts/{ig_fname}"

    # ----------------------------
    # ✅ Response
    # ----------------------------
    return JSONResponse({
        "status": "success",
        "facebook_post_url": fb_url,
        "instagram_post_url": ig_url,
        "caption": caption_text,
        "used_images": {
            "main": final_image_filename,
            "logo": logo_filename,
            "footer": footer_filename,
        }
    })


@app.post("/stock_image")
async def upload_stock_images(files: List[UploadFile] = File(...)):
    saved = []
    for f in files:
        if f.content_type not in ("image/jpeg", "image/png", "image/webp"):
            continue
        fn = save_upload_file(f, STOCK_DIR)
        saved.append({"filename": fn, "url": f"/static/stock_images/{fn}"})
    return {"saved": saved}


@app.delete("/stock_image/{filename}")
async def delete_stock(filename: str):
    ok = delete_stock_image(filename)
    if not ok:
        raise HTTPException(status_code=404, detail="file not found")
    return {"deleted": filename}


@app.get("/stock_list")
async def list_stock():
    files = []
    for p in sorted(STOCK_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.is_file():
            files.append({"filename": p.name, "url": f"/static/stock_images/{p.name}"})
    return {"stock": files}


# health
@app.get("/ping")
async def ping():
    return {"ping": "pong"}