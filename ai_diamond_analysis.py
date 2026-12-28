"""
AI Diamond Video Analysis — Streamlit app
Run:
    pip install -r requirements.txt
    streamlit run ai_diamond_analysis.py

AI analysis uses OpenAI vision when an API key is supplied. Without a key,
the app still extracts video frames and provides basic visual diagnostics.
This is an inspection aid, NOT a gemological grading/certification system.
"""

import io
import os
import re
import json
import socket
import ipaddress
from urllib.parse import urlparse, parse_qs

import streamlit as st
from PIL import Image

st.set_page_config(page_title="AI Diamond Analysis", page_icon="💎", layout="wide")

st.title("💎 AI Diamond Video Analysis")
st.caption("Public links • YouTube • VDB/page embeds • MP4 • Video upload • AI report")

st.info(
    "નોંધ: આ ટૂલ પ્રાથમિક visual analysis માટે છે. હીરાનું પ્રમાણિત grading, "
    "કેરેટ, clarity, color અથવા authenticity નક્કી કરવા માટે gemological lab જરૂરી છે."
)

def valid_public_url(url: str) -> bool:
    """Allow public HTTP(S) URLs; reject localhost and private/reserved IPs."""
    try:
        parsed = urlparse(url.strip())
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        host = parsed.hostname
        if host.lower() in ("localhost",):
            return False
        try:
            addresses = [ipaddress.ip_address(host)]
        except ValueError:
            addresses = [
                ipaddress.ip_address(item[4][0])
                for item in socket.getaddrinfo(host, None)
            ]
        return all(addr.is_global for addr in addresses)
    except Exception:
        return False

def youtube_id(url: str):
    try:
        p = urlparse(url)
        if p.hostname in ("youtu.be", "www.youtu.be"):
            return p.path.strip("/").split("/")[0]
        if p.hostname and ("youtube.com" in p.hostname):
            if p.path == "/watch":
                return parse_qs(p.query).get("v", [None])[0]
            match = re.match(r"/(embed|shorts)/([^/?]+)", p.path)
            if match:
                return match.group(2)
    except Exception:
        pass
    return None

def get_page_iframe(url: str):
    """Fetch a public page and return its first iframe URL, if present."""
    if not valid_public_url(url):
        raise ValueError("આ public HTTP/HTTPS URL માન્ય નથી.")
    import requests
    from bs4 import BeautifulSoup

    response = requests.get(
        url,
        timeout=12,
        headers={"User-Agent": "Mozilla/5.0 (compatible; DiamondViewer/1.0)"},
        allow_redirects=True,
    )
    response.raise_for_status()
    # Validate the final URL as well, including redirects.
    if not valid_public_url(response.url):
        raise ValueError("આ પેજ સુરક્ષિત public URL પર redirect થતું નથી.")
    soup = BeautifulSoup(response.text, "html.parser")
    iframe = soup.find("iframe", src=True)
    if not iframe:
        return None
    from urllib.parse import urljoin
    iframe_url = urljoin(response.url, iframe["src"])
    if not valid_public_url(iframe_url):
        return None
    return iframe_url

def read_video_frames(video_bytes: bytes, max_frames: int = 6):
    """Extract evenly spaced frames with OpenCV."""
    import cv2
    import numpy as np

    temp_path = None
    try:
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            f.write(video_bytes)
            temp_path = f.name

        cap = cv2.VideoCapture(temp_path)
        if not cap.isOpened():
            raise ValueError("વિડિયો વાંચી શકાયો નથી. MP4 અથવા supported format અજમાવો.")
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)
        duration = (total / fps) if fps > 0 else 0
        if total <= 0:
            raise ValueError("વિડિયોમાંથી frames મળ્યા નથી.")

        indices = np.linspace(0, max(total - 1, 0), min(max_frames, total), dtype=int)
        frames = []
        for idx in indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
            ok, frame = cap.read()
            if ok:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                frames.append(Image.fromarray(frame))
        cap.release()
        if not frames:
            raise ValueError("વિડિયો frames extract થઈ શક્યા નથી.")
        return frames, {"frame_count": total, "fps": round(fps, 2), "duration_seconds": round(duration, 2)}
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

def basic_visual_metrics(images):
    """Simple measurable image diagnostics; not diamond grading."""
    import numpy as np
    metrics = []
    for i, image in enumerate(images, start=1):
        arr = np.asarray(image.convert("RGB"), dtype=np.float32)
        brightness = float(arr.mean())
        contrast = float(arr.std())
        highlights = float((arr.mean(axis=2) > 235).mean() * 100)
        metrics.append({
            "frame": i,
            "average_brightness_0_255": round(brightness, 1),
            "pixel_contrast_stddev": round(contrast, 1),
            "bright_pixel_share_percent": round(highlights, 2),
        })
    return metrics

def openai_diamond_analysis(images, api_key, model):
    from openai import OpenAI
    import base64

    client = OpenAI(api_key=api_key)
    content = [{
        "type": "text",
        "text": (
            "Review these sampled frames from a video that may show a loose or mounted diamond. "
            "Describe only visible evidence: whether a diamond is visible, apparent shape/cut if "
            "reasonably observable, lighting/reflections, obstruction, focus, and limitations. "
            "Do NOT claim to determine carat weight, laboratory color/clarity grade, authenticity, "
            "treatment, or market value from video. If uncertain, say so. Return a concise report "
            "with sections: Visible observations, Video/image quality, What cannot be determined, "
            "Recommended next inspection."
        )
    }]
    for image in images[:6]:
        buf = io.BytesIO()
        image.thumbnail((900, 900))
        image.save(buf, format="JPEG", quality=82)
        encoded = base64.b64encode(buf.getvalue()).decode("ascii")
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{encoded}", "detail": "low"}
        })
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": content}],
        max_tokens=900,
    )
    return response.choices[0].message.content

def render_json_download(report):
    data = json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8")
    st.download_button(
        "⬇️ JSON Report Download",
        data=data,
        file_name="diamond_analysis_report.json",
        mime="application/json",
        use_container_width=True,
    )

tab_link, tab_upload, tab_report = st.tabs(
    ["🔗 Link / Viewer", "📤 Upload Video", "📄 Report"]
)

if "report" not in st.session_state:
    st.session_state.report = None
if "video_bytes" not in st.session_state:
    st.session_state.video_bytes = None
if "frames" not in st.session_state:
    st.session_state.frames = None

with tab_link:
    st.subheader("Public Video / Page Link")
    link = st.text_input(
        "YouTube, VDB public page, 360° viewer page અથવા Direct MP4 URL",
        placeholder="https://..."
    )
    if st.button("લિંક ખોલો / Detect કરો", key="open_link", use_container_width=True):
        if not valid_public_url(link):
            st.error("કૃપા કરીને માન્ય public HTTP/HTTPS link આપો.")
        else:
            yid = youtube_id(link)
            if yid:
                st.video(f"https://www.youtube.com/watch?v={yid}")
                st.success("YouTube link ઓળખાઈ ગઈ.")
                st.session_state.link_kind = "YouTube"
            elif urlparse(link).path.lower().endswith(".mp4"):
                st.video(link)
                st.success("Direct MP4 link ઓળખાઈ ગઈ.")
                st.session_state.link_kind = "Direct MP4"
            else:
                st.write("Page preview / iframe detection:")
                try:
                    iframe_url = get_page_iframe(link)
                    if iframe_url:
                        st.code(iframe_url)
                        st.markdown(f'<iframe src="{iframe_url}" width="100%" height="520" allowfullscreen></iframe>',
                                    unsafe_allow_html=True)
                        st.success("Iframe મળી આવ્યું. જો viewer embed મંજૂરી આપે તો તે અહીં દેખાશે.")
                        st.session_state.link_kind = "Public page / iframe"
                    else:
                        st.warning(
                            "આ પેજમાં સામાન્ય iframe મળ્યું નથી. કેટલીક સાઇટ્સ JavaScriptથી viewer બનાવે છે "
                            "અથવા embedding બંધ રાખે છે."
                        )
                        st.link_button("પેજ નવી ટેબમાં ખોલો", link)
                        st.session_state.link_kind = "Public page"
                except Exception as exc:
                    st.error(f"પેજ વાંચવામાં સમસ્યા: {exc}")
                    st.link_button("પેજ નવી ટેબમાં ખોલો", link)

    st.caption(
        "VDB/360° viewerનું embed ત્યારે જ દેખાશે જ્યારે તે સાઇટ જાહેર access અને iframe embedding મંજૂર કરે."
    )

with tab_upload:
    st.subheader("Upload Video")
    uploaded = st.file_uploader(
        "વિડિયો પસંદ કરો",
        type=["mp4", "mov", "avi", "mkv", "webm"],
        help="મોટી ફાઇલ માટે તમારા Streamlit serverની upload limit લાગુ પડશે."
    )
    if uploaded:
        video_bytes = uploaded.getvalue()
        st.session_state.video_bytes = video_bytes
        st.video(video_bytes)
        st.success(f"ફાઇલ તૈયાર: {uploaded.name} ({len(video_bytes) / (1024*1024):.1f} MB)")

        st.subheader("AI Diamond Analysis")
        api_key = st.text_input(
            "OpenAI API Key (વૈકલ્પિક)",
            type="password",
            value=os.getenv("OPENAI_API_KEY", ""),
            help="AI report માટે API key જરૂરી છે. Key આ appમાં session દરમિયાન જ વપરાય છે."
        )
        model = st.text_input("Vision model", value="gpt-4.1-mini")
        if st.button("💎 Analyze Video", type="primary", use_container_width=True):
            try:
                with st.spinner("વિડિયોમાંથી frames લેવામાં આવી રહ્યા છે..."):
                    frames, video_info = read_video_frames(video_bytes)
                    metrics = basic_visual_metrics(frames)
                    st.session_state.frames = frames

                ai_text = None
                if api_key.strip():
                    with st.spinner("AI visual analysis ચાલી રહ્યું છે..."):
                        ai_text = openai_diamond_analysis(frames, api_key.strip(), model.strip())
                else:
                    ai_text = (
                        "AI vision analysis ચલાવવામાં આવ્યું નથી કારણ કે API key આપવામાં આવી નથી. "
                        "નીચે માત્ર basic frame diagnostics છે."
                    )

                report = {
                    "application": "AI Diamond Video Analysis",
                    "analysis_type": "Preliminary visual inspection; not gemological grading",
                    "video": video_info,
                    "basic_frame_metrics": metrics,
                    "ai_visual_observations": ai_text,
                    "limitations": [
                        "Video frames cannot establish carat weight.",
                        "Video frames cannot provide certified color or clarity grades.",
                        "Authenticity, treatments, and origin require appropriate gemological testing.",
                        "Lighting, camera, compression, focus, and mounting can alter appearance."
                    ]
                }
                st.session_state.report = report
                st.success("Analysis પૂર્ણ થયું.")
            except Exception as exc:
                st.error(f"Analysis નિષ્ફળ થયું: {exc}")

        if st.session_state.frames:
            st.write("Sampled frames")
            cols = st.columns(min(3, len(st.session_state.frames)))
            for i, frame in enumerate(st.session_state.frames):
                with cols[i % len(cols)]:
                    st.image(frame, caption=f"Frame {i+1}", use_container_width=True)

with tab_report:
    st.subheader("JSON Analysis Report")
    if st.session_state.report:
        report = st.session_state.report
        st.markdown("**AI / Visual observations**")
        st.write(report.get("ai_visual_observations", ""))
        st.markdown("**Basic frame diagnostics**")
        st.dataframe(report.get("basic_frame_metrics", []), use_container_width=True)
        st.markdown("**Video information**")
        st.json(report.get("video", {}))
        render_json_download(report)
    else:
        st.info("પહેલા Upload Video tabમાં વિડિયો અપલોડ કરીને Analyze Video ચલાવો.")

st.divider()
st.caption("© AI Diamond Video Analysis • Prototype • Gemological certificateનો વિકલ્પ નથી.")
