"""
Suwak "przed / po": dwa obrazy nałożone na siebie, a przesuwanie suwaka odsłania jeden lub drugi.
Napisany w czystym HTML + JavaScript (kilka linijek), osadzony w aplikacji Streamlit.
"""
import base64
from pathlib import Path

import streamlit as st

MAX_WIDTH_PX = 600


class BeforeAfterSlider:
    @staticmethod
    def render(before: Path, after: Path, before_label: str, after_label: str,
               image_shape: tuple[int, int]) -> None:
        height, width = image_shape
        shown_height = int(MAX_WIDTH_PX * height / width)
        before_b64 = base64.b64encode(Path(before).read_bytes()).decode()
        after_b64 = base64.b64encode(Path(after).read_bytes()).decode()
        label = ("position:absolute;top:8px;padding:2px 8px;border-radius:4px;font:13px sans-serif;"
                 "color:#fff;background:rgba(0,0,0,.55);")
        html = f"""
<div style="position:relative;width:{MAX_WIDTH_PX}px;max-width:100%;aspect-ratio:{width}/{height};user-select:none">
  <img src="data:image/png;base64,{after_b64}" style="position:absolute;inset:0;width:100%;height:100%">
  <img id="before" src="data:image/png;base64,{before_b64}"
       style="position:absolute;inset:0;width:100%;height:100%;clip-path:inset(0 50% 0 0)">
  <div id="line" style="position:absolute;top:0;bottom:0;left:50%;width:2px;background:#fff;
       box-shadow:0 0 4px rgba(0,0,0,.8)"></div>
  <span style="{label}left:8px">{before_label}</span>
  <span style="{label}right:8px">{after_label}</span>
  <input id="slider" type="range" min="0" max="100" value="50"
         style="position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:ew-resize">
</div>
<script>
  const slider = document.getElementById("slider");
  slider.addEventListener("input", () => {{
    document.getElementById("before").style.clipPath = `inset(0 ${{100 - slider.value}}% 0 0)`;
    document.getElementById("line").style.left = slider.value + "%";
  }});
</script>"""
        # HTML budujemy sami z własnych obrazów, więc można go bezpiecznie osadzić z JavaScriptem.
        if hasattr(st, "iframe"):           # nowsze wersje Streamlit
            st.iframe(html, height=shown_height + 10)
        else:                               # starsze wersje Streamlit
            import streamlit.components.v1 as components
            components.html(html, height=shown_height + 10)
