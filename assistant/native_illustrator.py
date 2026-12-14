"""Procedural, model-free SVG illustration fallback.

This is a deterministic vector renderer, not a neural text-to-image model.
It creates editable SVG scenes from simple Russian/English subject keywords.
"""
from __future__ import annotations

import re
import time
import uuid
from pathlib import Path
from xml.sax.saxutils import escape


class NativeIllustrator:
    def __init__(self, root: Path):
        self.output_dir = Path(root) / "generated_images"

    @staticmethod
    def _palette(prompt: str):
        p = prompt.lower()
        if any(x in p for x in ("ноч", "night", "космос", "space")):
            return ("#10172f", "#263b70", "#f6d365")
        if any(x in p for x in ("море", "океан", "sea", "ocean")):
            return ("#b9e6f2", "#168aad", "#ffd166")
        if any(x in p for x in ("лес", "forest", "природ", "nature")):
            return ("#d9edc2", "#386641", "#f2cc8f")
        return ("#dceeff", "#78b9e8", "#ffbf69")

    def generate(self, prompt: str) -> Path:
        text = re.sub(r"^\s*(нарисуй|изобрази|создай|сгенерируй|draw|create|generate)\s+", "", str(prompt), flags=re.I).strip()
        if not text:
            raise ValueError("Опиши, что нужно нарисовать.")
        if len(text) > 1200:
            raise ValueError("Описание слишком длинное (максимум 1200 символов).")
        p = text.lower()
        sky, ground, accent = self._palette(p)
        title = escape(text[:120])
        stars = ""
        if any(x in p for x in ("ноч", "night", "космос", "space")):
            stars = "".join(f'<circle cx="{(i*83+31)%960}" cy="{(i*47+23)%330}" r="{2+i%3}" fill="#fff4c2"/>' for i in range(18))
        if any(x in p for x in ("горы", "гора", "mountain")):
            scene = '<path d="M0 510 L210 180 390 510 590 130 850 510 960 300 1100 540 H0Z" fill="#607d8b"/><path d="M210 180 l-55 90 60 -28 48 35z M590 130 l-65 95 67 -30 58 36z" fill="#f4f7f8"/>'
        elif any(x in p for x in ("город", "city", "дом", "house")):
            scene = "".join(f'<rect x="{x}" y="{420-h}" width="105" height="{h}" rx="5" fill="{c}"/>' for x,h,c in [(40,180,"#52677d"),(165,260,"#40566f"),(300,210,"#617b91"),(440,310,"#354a5f"),(600,220,"#536b83"),(755,275,"#40566f")])
            windows = []
            for x, h in [(40, 180), (165, 260), (300, 210), (440, 310), (600, 220), (755, 275)]:
                for j in range(3):
                    for k in range(max(1, h // 90)):
                        windows.append(f'<rect x="{x+14+j*24}" y="{420-h+25+k*34}" width="11" height="15" rx="2"/>')
            scene += '<g fill="#ffe6a7">' + ''.join(windows) + '</g>'
        elif any(x in p for x in ("море", "океан", "sea", "ocean")):
            scene = '<circle cx="760" cy="180" r="75" fill="#ffe29a"/><path d="M0 390 Q180 340 360 390 T720 390 T1080 390 V760 H0Z" fill="#168aad"/><path d="M0 500 Q180 450 360 500 T720 500 T1080 500" fill="none" stroke="#bde0fe" stroke-width="16"/>'
        elif any(x in p for x in ("кот", "кошка", "cat")):
            scene = '<ellipse cx="540" cy="485" rx="170" ry="190" fill="#f4a261"/><circle cx="540" cy="280" r="145" fill="#e9a15b"/><path d="M420 190 L390 65 500 145 M580 145 L690 65 660 195" fill="#e9a15b" stroke="#9c6644" stroke-width="12"/><circle cx="490" cy="280" r="13"/><circle cx="590" cy="280" r="13"/><path d="M520 330 Q540 350 560 330 M540 340 Q510 390 480 360 M540 340 Q570 390 600 360" fill="none" stroke="#5b4636" stroke-width="9" stroke-linecap="round"/>'
        elif any(x in p for x in ("собак", "пёс", "пес", "dog")):
            scene = '<ellipse cx="540" cy="490" rx="180" ry="165" fill="#c58c5a"/><circle cx="540" cy="285" r="145" fill="#d5a06b"/><ellipse cx="410" cy="260" rx="55" ry="110" fill="#8b5e3c"/><ellipse cx="670" cy="260" rx="55" ry="110" fill="#8b5e3c"/><circle cx="490" cy="275" r="13"/><circle cx="590" cy="275" r="13"/><ellipse cx="540" cy="335" rx="35" ry="24" fill="#49352a"/>'
        else:
            scene = '<circle cx="760" cy="170" r="76" fill="#ffe29a"/><path d="M0 520 Q250 400 480 520 T960 500 V760 H0Z" fill="#5b9b75"/><path d="M0 610 Q300 540 600 620 T960 600 V760 H0Z" fill="#397a59"/>'
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="960" height="720" viewBox="0 0 960 720">
<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="{sky}"/><stop offset="1" stop-color="#fff3d6"/></linearGradient></defs>
<rect width="960" height="720" fill="url(#sky)"/>{stars}{scene}
<rect x="20" y="650" width="920" height="48" rx="14" fill="#102a43" opacity=".78"/>
<text x="480" y="681" text-anchor="middle" font-family="sans-serif" font-size="20" fill="white">{title}</text>
</svg>'''
        self.output_dir.mkdir(parents=True, exist_ok=True)
        target = self.output_dir / (time.strftime("dimasik_vector_%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6] + ".svg")
        target.write_text(svg, encoding="utf-8")
        return target
