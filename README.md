---
title: AI Poster Editor
emoji: 🎨
colorFrom: blue
colorTo: purple
sdk: gradio
sdk_version: 4.19.2
app_file: app.py
license: mit
---

# AI Poster Editor

An end-to-end AI poster workflow: generate a professional poster with SDXL, then edit every text layer (headline, sub-headline, bullets, CTA) in a Gradio web UI and download the resized result for any social platform.

## What this project does

1. **Generate** an AI poster and a matching metadata JSON with the included SDXL-based notebook pipeline.
2. **Edit** text content, positions, font, color, and size for every layer in the Gradio app.
3. **Preview** changes instantly on a scaled-down canvas.
4. **Download** the final poster at the original size or resized for Instagram / Facebook with white letter-box padding.

## Features

- **Layer-based editor**: Select and edit headline, sub-headline, bullets, and CTA independently.
- **Live preview**: Updates render at 1/4 resolution so the UI stays fast.
- **Font dropdown**: System fonts plus optional custom fonts from a `fonts/` folder.
- **Download presets**: Original, Instagram (1080x1080 / 1080x1920), Facebook (1200x630 / 1200x1600).
- **Metadata export**: Download an updated JSON that reflects all edits.
- **HF Spaces ready**: `packages.txt` installs system font packages automatically.

## Included files

| File | Purpose |
|------|---------|
| `app.py` | Gradio application (upload, editor, preview, download) |
| `packages.txt` | Debian font packages installed on HuggingFace Spaces |
| `requirements.txt` | Python dependencies |
| `README.md` | This file |
| `.gitattributes` | Text/binary handling for Git |
| `.gitignore` | Keeps helper scripts and generated files out of the repo |
| `fonts/` (optional) | Drop TTF/OTF files here for extra fonts |

## Technology stack

- **UI**: [Gradio](https://www.gradio.app/) 4.19.2
- **Image processing**: Pillow (PIL)
- **Background generation**: SDXL (in the local notebook pipeline)
- **Deployment**: HuggingFace Spaces with `gradio` SDK

## Quick start

### Run on HuggingFace Spaces

1. Create a new Space with the **Gradio** SDK.
2. Push these files from the repo root:
   - `app.py`
   - `packages.txt`
   - `requirements.txt`
   - `README.md`
   - `.gitattributes`
   - `.gitignore`
   - optional `fonts/` folder
3. The Space will install system fonts from `packages.txt` and launch `app.py`.

### Run locally

```bash
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open the printed local URL in your browser.

## How to use the editor

1. **Upload poster image** and the matching `poster_metadata.json` file.
2. Select a **Layer** from the dropdown.
3. Edit **text**, **position**, **font**, **size**, **color**, and **align** for that layer.
4. Click **Apply Changes** to update the preview.
5. Choose a **Download size** preset.
6. Click **Download Final Poster** to save the PNG.

## Metadata JSON schema

```json
{
  "template_id": "healthcare_clean",
  "canvas_width": 1024,
  "canvas_height": 1024,
  "headline": {
    "text": "Your Headline",
    "position": [100, 100],
    "font": "DejaVuSans-Bold.ttf",
    "font_size": 72,
    "color": [255, 255, 255],
    "alignment": "center"
  },
  "subhead": { ... },
  "bullets": { ... },
  "cta": { ... }
}
```

Each text block is stored as a **layer**. The editor reads this file, lets you modify layers, and writes an updated version when you download.

## Font management

- The app scans `/usr/share/fonts`, `~/.fonts`, and a local `fonts/` folder for `.ttf`/`.otf` files.
- `packages.txt` installs `fonts-noto`, `fonts-liberation`, and `fonts-dejavu-core` on HuggingFace Spaces.
- To add more fonts, create a `fonts/` folder in the repo root and drop `.ttf`/`.otf` files inside.

### Recommended free fonts by industry

- **Healthcare**: [Open Sans](https://fonts.google.com/specimen/Open+Sans), [Lato](https://fonts.google.com/specimen/Lato), [Roboto](https://fonts.google.com/specimen/Roboto)
- **Hospitality / Luxury**: [Playfair Display](https://fonts.google.com/specimen/Playfair+Display), [Montserrat](https://fonts.google.com/specimen/Montserrat), [Cormorant Garamond](https://fonts.google.com/specimen/Cormorant+Garamond)

After downloading from Google Fonts, copy the `.ttf` files into `fonts/` and restart the app.

## Download size presets

| Preset | Dimensions | Use case |
|--------|------------|----------|
| Original | Source image size | Print / master asset |
| Instagram Square | 1080 x 1080 | Instagram feed |
| Instagram Story | 1080 x 1920 | Instagram stories / reels |
| Facebook Post | 1200 x 630 | Facebook feed |
| Facebook Portrait | 1200 x 1600 | Facebook / Instagram portrait |

Resizing preserves aspect ratio and adds **white letter-box padding** if the target aspect ratio differs.

## Development notes

- `app.py` is the single entry point for both local and HuggingFace deployment.
- Helper scripts, notebooks, and generated PNGs are excluded by `.gitignore`.
- The project was refactored from a Flask prototype into a Gradio app for easier HF Spaces deployment.

## Contributing

Phase 1 is focused on text editing and social-size exports. Future phases may include:

- Drag-and-drop layer positioning
- More text effects (shadow, outline)
- Template gallery
- Batch editing

## License

MIT
