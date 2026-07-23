import gradio as gr
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
import os
import uuid
import traceback


def list_available_fonts():
    fonts = []
    search_roots = [
        "/usr/share/fonts",
        "/usr/local/share/fonts",
        os.path.join(os.getcwd(), "fonts"),
    ]
    exts = (".ttf", ".otf")
    for root in search_roots:
        if not root or not os.path.exists(root):
            continue
        for dirpath, _, filenames in os.walk(root):
            for fn in filenames:
                if fn.lower().endswith(exts):
                    fonts.append(fn)
    fonts = sorted(set(fonts), key=lambda x: x.lower())
    if not fonts:
        fonts = [
            "DejaVuSerif.ttf",
            "DejaVuSerif-Bold.ttf",
            "DejaVuSerif-Italic.ttf",
            "DejaVuSerif-BoldItalic.ttf",
            "DejaVuSans.ttf",
            "DejaVuSans-Bold.ttf",
            "DejaVuSans-Oblique.ttf",
            "DejaVuSans-BoldOblique.ttf",
        ]
    return fonts


AVAILABLE_FONTS = list_available_fonts()


DEFAULT_FORM_VALUES = None


def resolve_font_path(font_name):
    if not font_name:
        return None
    if os.path.exists(font_name):
        return font_name
    search_roots = [
        "/usr/share/fonts",
        "/usr/local/share/fonts",
        os.path.join(os.getcwd(), "fonts"),
    ]
    for root in search_roots:
        if not root or not os.path.exists(root):
            continue
        for dirpath, _, filenames in os.walk(root):
            if font_name in filenames:
                return os.path.join(dirpath, font_name)
    return None


def load_font(font_name, size=32):
    try:
        path = resolve_font_path(font_name)
        if path:
            return ImageFont.truetype(path, int(size))
        return ImageFont.truetype(font_name, int(size))
    except Exception:
        return ImageFont.load_default()


def _ensure_pil_image(img):
    if img is None:
        return None
    if isinstance(img, Image.Image):
        return img
    if isinstance(img, np.ndarray):
        if img.ndim == 2:
            return Image.fromarray(img.astype(np.uint8), mode="L")
        if img.ndim == 3 and img.shape[2] in (3, 4):
            return Image.fromarray(img.astype(np.uint8))
    return img


def draw_text_with_stroke(draw, text, font, position, color, stroke_width=3):
    x, y = position
    stroke_color = '#000000'
    for offset_x, offset_y in [(-1, -1), (1, -1), (-1, 1), (1, 1)]:
        stroke_pos = (x + offset_x * stroke_width // 3, y + offset_y * stroke_width // 3)
        draw.text(stroke_pos, text, font=font, fill=stroke_color)
    draw.text(position, text, font=font, fill=color)


def render_poster_from_metadata(background_img, metadata):
    try:
        canvas = background_img.copy().convert('RGBA')
        draw = ImageDraw.Draw(canvas)

        for layer in metadata.get('layers', []):
            if layer.get('type') == 'text':
                pos = layer.get('position', {})
                style = layer.get('style', {})
                content = layer.get('content', '')
                font = load_font(style.get('font_family', 'DejaVuSerif.ttf'), style.get('font_size', 32))
                draw_text_with_stroke(
                    draw, content, font,
                    (int(pos.get('x', 0)), int(pos.get('y', 0))),
                    style.get('color', '#FFFFFF'),
                    stroke_width=int(style.get('stroke_width', 3))
                )

            elif layer.get('type') == 'button':
                pos = layer.get('position', {})
                style = layer.get('style', {})
                content = layer.get('content', '')
                font = load_font(style.get('font_family', 'DejaVuSans-Bold.ttf'), style.get('font_size', 24))

                button_color = style.get('background_color', '#007ACC')
                x1 = int(pos.get('x', 0))
                y1 = int(pos.get('y', 0))
                w = int(pos.get('width', 350))
                h = int(pos.get('height', 70))
                draw.rounded_rectangle(
                    [x1, y1, x1 + w, y1 + h],
                    radius=int(style.get('border_radius', 8)),
                    fill=button_color
                )

                bbox = draw.textbbox((0, 0), content, font=font)
                text_width = bbox[2] - bbox[0]
                text_height = bbox[3] - bbox[1]
                text_x = x1 + (w - text_width) // 2
                text_y = y1 + (h - text_height) // 2
                draw.text((text_x, text_y), content, font=font, fill=style.get('color', '#FFFFFF'))

        return canvas

    except Exception as e:
        print(f"Error rendering: {e}")
        traceback.print_exc()
        return background_img


def _scale_metadata(metadata, scale_x, scale_y, offset_x=0, offset_y=0):
    md = json.loads(json.dumps(metadata))
    canvas = md.get("canvas") or {}
    if "width" in canvas:
        canvas["width"] = int(round(canvas["width"] * scale_x))
    if "height" in canvas:
        canvas["height"] = int(round(canvas["height"] * scale_y))
    md["canvas"] = canvas

    for layer in md.get("layers", []):
        pos = layer.get("position") or {}
        if "x" in pos:
            pos["x"] = int(round(pos["x"] * scale_x + offset_x))
        if "y" in pos:
            pos["y"] = int(round(pos["y"] * scale_y + offset_y))
        if "width" in pos:
            pos["width"] = int(round(pos["width"] * scale_x))
        if "height" in pos:
            pos["height"] = int(round(pos["height"] * scale_y))
        layer["position"] = pos

        style = layer.get("style") or {}
        s = float(min(scale_x, scale_y))
        if "font_size" in style:
            style["font_size"] = int(max(1, round(style["font_size"] * s)))
        if "stroke_width" in style:
            style["stroke_width"] = int(max(0, round(style["stroke_width"] * s)))
        if "border_radius" in style:
            style["border_radius"] = int(max(0, round(style["border_radius"] * s)))
        layer["style"] = style

    return md


def _fit_background_to_target(background_img, target_w, target_h, pad_color=(255, 255, 255, 255)):
    """Resize background to fit within target while preserving aspect ratio; pad (letterbox) as needed.

    Returns: (new_bg, scale, offset_x, offset_y)
    scale is uniform.
    """
    src_w, src_h = background_img.size
    if src_w <= 0 or src_h <= 0:
        raise ValueError("Invalid background dimensions")

    scale = min(target_w / src_w, target_h / src_h)
    new_w = int(round(src_w * scale))
    new_h = int(round(src_h * scale))
    resized = background_img.convert("RGBA").resize((new_w, new_h), resample=Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (int(target_w), int(target_h)), pad_color)
    offset_x = (target_w - new_w) // 2
    offset_y = (target_h - new_h) // 2
    canvas.paste(resized, (int(offset_x), int(offset_y)))
    return canvas, scale, offset_x, offset_y


def create_basic_metadata():
    return {
        "version": "2.0",
        "canvas": {"width": 1024, "height": 1024},
        "layers": [
            {
                "id": "headline",
                "type": "text",
                "content": "Your Headline Here",
                "position": {"x": 100, "y": 150, "width": 600, "height": 100},
                "style": {"font_family": "DejaVuSerif-Bold.ttf", "font_size": 48, "color": "#FFFFFF", "stroke_width": 9},
            },
            {
                "id": "subhead",
                "type": "text",
                "content": "Your Subhead Here",
                "position": {"x": 100, "y": 280, "width": 500, "height": 60},
                "style": {"font_family": "DejaVuSerif.ttf", "font_size": 36, "color": "#FFFFFF", "stroke_width": 7},
            },
            {
                "id": "bullet_0",
                "type": "text",
                "content": "\u2713 First benefit",
                "position": {"x": 100, "y": 380, "width": 650, "height": 50},
                "style": {"font_family": "DejaVuSerif.ttf", "font_size": 28, "color": "#FFFFFF", "stroke_width": 5},
            },
            {
                "id": "bullet_1",
                "type": "text",
                "content": "\u2713 Second benefit",
                "position": {"x": 100, "y": 450, "width": 650, "height": 50},
                "style": {"font_family": "DejaVuSerif.ttf", "font_size": 28, "color": "#FFFFFF", "stroke_width": 5},
            },
            {
                "id": "bullet_2",
                "type": "text",
                "content": "\u2713 Third benefit",
                "position": {"x": 100, "y": 520, "width": 650, "height": 50},
                "style": {"font_family": "DejaVuSerif.ttf", "font_size": 28, "color": "#FFFFFF", "stroke_width": 5},
            },
            {
                "id": "cta",
                "type": "button",
                "content": "Order Now",
                "position": {"x": 100, "y": 620, "width": 350, "height": 70},
                "style": {"font_family": "DejaVuSans-Bold.ttf", "font_size": 24, "color": "#FFFFFF", "background_color": "#8B4513", "border_radius": 8},
            },
        ],
    }


def extract_metadata_values(metadata):
    defaults = {
        "headline": ("Your Headline Here", 100, 150, 600, 100, "DejaVuSerif-Bold.ttf", 48, "#FFFFFF"),
        "subhead": ("Your Subhead Here", 100, 280, 500, 60, "DejaVuSerif.ttf", 36, "#FFFFFF"),
        "bullet_0": ("\u2713 First benefit", 100, 380, 650, 50, "DejaVuSerif.ttf", 28, "#FFFFFF"),
        "bullet_1": ("\u2713 Second benefit", 100, 450, 650, 50, "DejaVuSerif.ttf", 28, "#FFFFFF"),
        "bullet_2": ("\u2713 Third benefit", 100, 520, 650, 50, "DejaVuSerif.ttf", 28, "#FFFFFF"),
        "cta": ("Order Now", 100, 620, 350, 70, "DejaVuSans-Bold.ttf", 24, "#FFFFFF", "#8B4513"),
    }

    values = []
    for layer_id in ["headline", "subhead", "bullet_0", "bullet_1", "bullet_2", "cta"]:
        found = None
        for layer in metadata.get('layers', []):
            if layer.get('id') == layer_id:
                found = layer
                break
        if not found:
            values.extend(defaults[layer_id])
            continue

        pos = found.get('position', {})
        style = found.get('style', {})
        if layer_id == 'cta':
            values.extend([
                found.get('content', defaults[layer_id][0]),
                int(pos.get('x', defaults[layer_id][1])),
                int(pos.get('y', defaults[layer_id][2])),
                int(pos.get('width', defaults[layer_id][3])),
                int(pos.get('height', defaults[layer_id][4])),
                style.get('font_family', defaults[layer_id][5]),
                int(style.get('font_size', defaults[layer_id][6])),
                style.get('color', defaults[layer_id][7]),
                style.get('background_color', defaults[layer_id][8]),
            ])
        else:
            values.extend([
                found.get('content', defaults[layer_id][0]),
                int(pos.get('x', defaults[layer_id][1])),
                int(pos.get('y', defaults[layer_id][2])),
                int(pos.get('width', defaults[layer_id][3])),
                int(pos.get('height', defaults[layer_id][4])),
                style.get('font_family', defaults[layer_id][5]),
                int(style.get('font_size', defaults[layer_id][6])),
                style.get('color', defaults[layer_id][7]),
            ])

    return values


DEFAULT_FORM_VALUES = extract_metadata_values(create_basic_metadata())


with gr.Blocks(title="AI Poster Editor", theme=gr.themes.Soft()) as demo:
    gr.Markdown("# AI Poster Editor")
    gr.Markdown("Upload your **background** and **poster_metadata.json**, then edit typography, color, size, and positions.")

    poster_state = gr.State(None)
    metadata_state = gr.State(None)

    with gr.Row():
        with gr.Column():
            poster_input = gr.Image(label="Background Image", type="filepath", height=256, width=256)
            metadata_input = gr.File(label="Metadata JSON", file_types=[".json"])
            load_btn = gr.Button("Load Files", variant="primary")

    status_text = gr.Textbox(label="Status", value="Ready...", interactive=False)

    with gr.Row(visible=False) as editor_section:
        with gr.Column():
            with gr.Row():
                preview_btn = gr.Button("Preview Changes", variant="primary")
                download_btn = gr.Button("Download Files", variant="secondary")
                reset_btn = gr.Button("Reset", variant="stop")

                download_size = gr.Dropdown(
                    label="Download Size",
                    choices=[
                        "Original (same as uploaded)",
                        "Instagram Square 1080x1080",
                        "Instagram Portrait 1080x1350",
                        "Facebook Post 1200x1200",
                    ],
                    value="Original (same as uploaded)",
                    interactive=True,
                )

            current_image = gr.Image(label="Preview", interactive=False, height=256, width=256)

            gr.Markdown("## Layer Controls")

            def bullet_group(title):
                with gr.Group():
                    gr.Markdown(f"### {title}")
                    t = gr.Textbox(label="Text", lines=2)
                    with gr.Row():
                        x = gr.Number(label="X", precision=0)
                        y = gr.Number(label="Y", precision=0)
                    with gr.Row():
                        w = gr.Number(label="Width", precision=0)
                        h = gr.Number(label="Height", precision=0)
                    with gr.Row():
                        f = gr.Dropdown(label="Font", choices=AVAILABLE_FONTS, interactive=True)
                        s = gr.Number(label="Size", minimum=12, maximum=140)
                    c = gr.ColorPicker(label="Color")
                return t, x, y, w, h, f, s, c

            def cta_group():
                with gr.Group():
                    gr.Markdown("### CTA Button")
                    t = gr.Textbox(label="Text", lines=1)
                    with gr.Row():
                        x = gr.Number(label="X", precision=0)
                        y = gr.Number(label="Y", precision=0)
                    with gr.Row():
                        w = gr.Number(label="Width", precision=0)
                        h = gr.Number(label="Height", precision=0)
                    with gr.Row():
                        f = gr.Dropdown(label="Font", choices=AVAILABLE_FONTS, interactive=True)
                        s = gr.Number(label="Size", minimum=12, maximum=140)
                    with gr.Row():
                        tc = gr.ColorPicker(label="Text Color")
                        bg = gr.ColorPicker(label="Button Color")
                return t, x, y, w, h, f, s, tc, bg

            # Grid layout: 2 columns per row
            with gr.Row():
                with gr.Column():
                    with gr.Group():
                        gr.Markdown("### Headline")
                        headline_text = gr.Textbox(label="Text", lines=2)
                        with gr.Row():
                            headline_x = gr.Number(label="X", precision=0)
                            headline_y = gr.Number(label="Y", precision=0)
                        with gr.Row():
                            headline_w = gr.Number(label="Width", precision=0)
                            headline_h = gr.Number(label="Height", precision=0)
                        with gr.Row():
                            headline_font = gr.Dropdown(label="Font", choices=AVAILABLE_FONTS, interactive=True)
                            headline_size = gr.Number(label="Size", minimum=12, maximum=140)
                        headline_color = gr.ColorPicker(label="Color")

                with gr.Column():
                    with gr.Group():
                        gr.Markdown("### Subhead")
                        subhead_text = gr.Textbox(label="Text", lines=2)
                        with gr.Row():
                            subhead_x = gr.Number(label="X", precision=0)
                            subhead_y = gr.Number(label="Y", precision=0)
                        with gr.Row():
                            subhead_w = gr.Number(label="Width", precision=0)
                            subhead_h = gr.Number(label="Height", precision=0)
                        with gr.Row():
                            subhead_font = gr.Dropdown(label="Font", choices=AVAILABLE_FONTS, interactive=True)
                            subhead_size = gr.Number(label="Size", minimum=12, maximum=140)
                        subhead_color = gr.ColorPicker(label="Color")

            with gr.Row():
                with gr.Column():
                    bullet0_text, bullet0_x, bullet0_y, bullet0_w, bullet0_h, bullet0_font, bullet0_size, bullet0_color = bullet_group("Bullet 1")
                with gr.Column():
                    bullet1_text, bullet1_x, bullet1_y, bullet1_w, bullet1_h, bullet1_font, bullet1_size, bullet1_color = bullet_group("Bullet 2")

            with gr.Row():
                with gr.Column():
                    bullet2_text, bullet2_x, bullet2_y, bullet2_w, bullet2_h, bullet2_font, bullet2_size, bullet2_color = bullet_group("Bullet 3")
                with gr.Column():
                    cta_text, cta_x, cta_y, cta_w, cta_h, cta_font, cta_size, cta_color, cta_bg = cta_group()

    with gr.Row(visible=False) as download_section:
        download_image = gr.File(label="Download Poster")
        download_metadata = gr.File(label="Download Metadata")

    def load_files(poster_file, metadata_file):
        try:
            if poster_file is None:
                return (
                    None,
                    "ERROR: Please upload a background image",
                    gr.update(visible=False),
                    gr.update(visible=False),
                    None,
                    *DEFAULT_FORM_VALUES,
                )
            poster_img = Image.open(poster_file)
            metadata = create_basic_metadata()
            if metadata_file is not None:
                with open(metadata_file, 'r', encoding='utf-8') as f:
                    metadata = json.load(f)
            values = extract_metadata_values(metadata)
            preview_img = render_poster_from_metadata(poster_img, metadata)
            return (
                poster_img,
                f"Loaded {len(metadata.get('layers', []))} layers",
                gr.update(visible=True),
                gr.update(visible=False),
                np.array(preview_img.convert('RGB')),
                *values,
            )
        except Exception as e:
            traceback.print_exc()
            return (
                None,
                f"ERROR: {str(e)}",
                gr.update(visible=False),
                gr.update(visible=False),
                None,
                *DEFAULT_FORM_VALUES,
            )

    def build_metadata_from_form(
        h_text, h_x, h_y, h_w, h_h, h_font, h_size, h_color,
        s_text, s_x, s_y, s_w, s_h, s_font, s_size, s_color,
        b0_text, b0_x, b0_y, b0_w, b0_h, b0_font, b0_size, b0_color,
        b1_text, b1_x, b1_y, b1_w, b1_h, b1_font, b1_size, b1_color,
        b2_text, b2_x, b2_y, b2_w, b2_h, b2_font, b2_size, b2_color,
        c_text, c_x, c_y, c_w, c_h, c_font, c_size, c_color, c_bg,
    ):
        return {
            "version": "2.0",
            "canvas": {"width": 1024, "height": 1024},
            "layers": [
                {"id": "headline", "type": "text", "content": h_text, "position": {"x": int(h_x), "y": int(h_y), "width": int(h_w), "height": int(h_h)},
                 "style": {"font_family": h_font, "font_size": int(h_size), "color": h_color, "stroke_width": 10}},
                {"id": "subhead", "type": "text", "content": s_text, "position": {"x": int(s_x), "y": int(s_y), "width": int(s_w), "height": int(s_h)},
                 "style": {"font_family": s_font, "font_size": int(s_size), "color": s_color, "stroke_width": 7}},
                {"id": "bullet_0", "type": "text", "content": b0_text, "position": {"x": int(b0_x), "y": int(b0_y), "width": int(b0_w), "height": int(b0_h)},
                 "style": {"font_family": b0_font, "font_size": int(b0_size), "color": b0_color, "stroke_width": 5}},
                {"id": "bullet_1", "type": "text", "content": b1_text, "position": {"x": int(b1_x), "y": int(b1_y), "width": int(b1_w), "height": int(b1_h)},
                 "style": {"font_family": b1_font, "font_size": int(b1_size), "color": b1_color, "stroke_width": 5}},
                {"id": "bullet_2", "type": "text", "content": b2_text, "position": {"x": int(b2_x), "y": int(b2_y), "width": int(b2_w), "height": int(b2_h)},
                 "style": {"font_family": b2_font, "font_size": int(b2_size), "color": b2_color, "stroke_width": 5}},
                {"id": "cta", "type": "button", "content": c_text, "position": {"x": int(c_x), "y": int(c_y), "width": int(c_w), "height": int(c_h)},
                 "style": {"font_family": c_font, "font_size": int(c_size), "color": c_color, "background_color": c_bg, "border_radius": 8}},
            ],
        }

    def do_preview(poster_img, *form_values):
        try:
            if poster_img is None:
                return None, "ERROR: Please load a background first"
            md = build_metadata_from_form(*form_values)
            out = render_poster_from_metadata(poster_img, md)
            return np.array(out.convert('RGB')), "Preview updated"
        except Exception as e:
            traceback.print_exc()
            return None, f"ERROR: {str(e)}"

    def do_download(poster_img, download_size_choice, *form_values):
        try:
            if poster_img is None:
                return None, None, "ERROR: Please load a background first", gr.update(visible=False)

            poster_img = _ensure_pil_image(poster_img)

            md = build_metadata_from_form(*form_values)

            size_map = {
                "Original (same as uploaded)": None,
                "Instagram Square 1080x1080": (1080, 1080),
                "Instagram Portrait 1080x1350": (1080, 1350),
                "Facebook Post 1200x1200": (1200, 1200),
            }
            target = size_map.get(download_size_choice)

            if target is None:
                out = render_poster_from_metadata(poster_img, md)
            else:
                target_w, target_h = target
                bg_fit, scale, off_x, off_y = _fit_background_to_target(poster_img, target_w, target_h)
                md_scaled = _scale_metadata(md, scale, scale, offset_x=off_x, offset_y=off_y)
                md_scaled["canvas"] = {"width": int(target_w), "height": int(target_h)}
                out = render_poster_from_metadata(bg_fit, md_scaled)

            img_path = os.path.join('/tmp', f"poster_{uuid.uuid4().hex[:8]}.png")
            md_path = os.path.join('/tmp', f"metadata_{uuid.uuid4().hex[:8]}.json")
            out.save(img_path, format='PNG')
            with open(md_path, 'w', encoding='utf-8') as f:
                if target is None:
                    json.dump(md, f, indent=2)
                else:
                    json.dump(md_scaled, f, indent=2)

            w, h = out.size
            return img_path, md_path, f"Files ready: {download_size_choice} ({w}x{h})", gr.update(visible=True)
        except Exception as e:
            traceback.print_exc()
            return None, None, f"ERROR: {str(e)}", gr.update(visible=False)

    def do_reset():
        return (None, "Reset complete", gr.update(visible=False), gr.update(visible=False))

    # Wire events
    load_btn.click(
        load_files,
        inputs=[poster_input, metadata_input],
        outputs=[
            poster_state, status_text, editor_section, download_section,
            current_image,
            headline_text, headline_x, headline_y, headline_w, headline_h, headline_font, headline_size, headline_color,
            subhead_text, subhead_x, subhead_y, subhead_w, subhead_h, subhead_font, subhead_size, subhead_color,
            bullet0_text, bullet0_x, bullet0_y, bullet0_w, bullet0_h, bullet0_font, bullet0_size, bullet0_color,
            bullet1_text, bullet1_x, bullet1_y, bullet1_w, bullet1_h, bullet1_font, bullet1_size, bullet1_color,
            bullet2_text, bullet2_x, bullet2_y, bullet2_w, bullet2_h, bullet2_font, bullet2_size, bullet2_color,
            cta_text, cta_x, cta_y, cta_w, cta_h, cta_font, cta_size, cta_color, cta_bg,
        ]
    )

    preview_btn.click(
        do_preview,
        inputs=[
            poster_state,
            headline_text, headline_x, headline_y, headline_w, headline_h, headline_font, headline_size, headline_color,
            subhead_text, subhead_x, subhead_y, subhead_w, subhead_h, subhead_font, subhead_size, subhead_color,
            bullet0_text, bullet0_x, bullet0_y, bullet0_w, bullet0_h, bullet0_font, bullet0_size, bullet0_color,
            bullet1_text, bullet1_x, bullet1_y, bullet1_w, bullet1_h, bullet1_font, bullet1_size, bullet1_color,
            bullet2_text, bullet2_x, bullet2_y, bullet2_w, bullet2_h, bullet2_font, bullet2_size, bullet2_color,
            cta_text, cta_x, cta_y, cta_w, cta_h, cta_font, cta_size, cta_color, cta_bg,
        ],
        outputs=[current_image, status_text]
    )

    download_btn.click(
        do_download,
        inputs=[
            poster_state,
            download_size,
            headline_text, headline_x, headline_y, headline_w, headline_h, headline_font, headline_size, headline_color,
            subhead_text, subhead_x, subhead_y, subhead_w, subhead_h, subhead_font, subhead_size, subhead_color,
            bullet0_text, bullet0_x, bullet0_y, bullet0_w, bullet0_h, bullet0_font, bullet0_size, bullet0_color,
            bullet1_text, bullet1_x, bullet1_y, bullet1_w, bullet1_h, bullet1_font, bullet1_size, bullet1_color,
            bullet2_text, bullet2_x, bullet2_y, bullet2_w, bullet2_h, bullet2_font, bullet2_size, bullet2_color,
            cta_text, cta_x, cta_y, cta_w, cta_h, cta_font, cta_size, cta_color, cta_bg,
        ],
        outputs=[download_image, download_metadata, status_text, download_section]
    )

    reset_btn.click(
        do_reset,
        inputs=[],
        outputs=[poster_state, status_text, editor_section, download_section]
    )


if __name__ == "__main__":
    demo.queue()
    demo.launch()
