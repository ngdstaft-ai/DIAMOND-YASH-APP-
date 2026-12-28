import streamlit as st
import cv2
import os
import re
import json
import base64
import tempfile
import requests
import subprocess
import sys
from urllib.parse import urlparse, urljoin

st.set_page_config(page_title="DIAMOND AI SCANNER", page_icon="💎", layout="wide")

st.markdown("""
<style>
.main {max-width: 1100px; padding-top: 1.5rem;}
.hero {padding: 1.2rem 1.4rem; border-radius: 16px; background: linear-gradient(120deg,#101827,#263b59); color: white; margin-bottom: 1rem;}
.small-note {color: #777; font-size: .9rem;}
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="hero"><h1>💎 DIAMOND AI SCANNER</h1><p>Upload a diamond video or paste a supported video/page link for cautious visual analysis.</p></div>', unsafe_allow_html=True)

def extract_video_url_from_page(page_url: str) -> str:
    """Find a publicly exposed video URL in a webpage. Does not bypass login or access controls."""
    headers = {"User-Agent": "Mozilla/5.0 (compatible; DiamondAIScanner/1.0)"}
    response = requests.get(page_url, headers=headers, timeout=25, allow_redirects=True)
    response.raise_for_status()
    html = response.text[:5_000_000]

    patterns = [
        r'<video[^>]+src=["\\\']([^"\\\']+)',
        r'<source[^>]+src=["\\\']([^"\\\']+)',
        r'"contentUrl"\s*:\s*"([^"]+)"',
        r'"videoUrl"\s*:\s*"([^"]+)"',
        r'"src"\s*:\s*"(https?://[^"]+\.(?:mp4|mov|webm)(?:\?[^"]*)?)"',
    ]
    for pattern in patterns:
        match = re.search(pattern, html, flags=re.IGNORECASE)
        if match:
            candidate = match.group(1).replace("\\u0026", "&").replace("\\/", "/")
            candidate = urljoin(page_url, candidate)
            if candidate.startswith(("http://", "https://")):
                return candidate
    raise ValueError(
        "આ પેજમાંથી જાહેર Video URL મળ્યો નથી. VDB લિંક Login/permission પાછળ હોઈ શકે છે. "
        "એવા કિસ્સામાં વીડિયો ડાઉનલોડ કરીને Upload Video વિકલ્પ વાપરો."
    )

def download_direct_video(url: str, out_path: str):
    headers = {"User-Agent": "Mozilla/5.0"}
    with requests.get(url, headers=headers, stream=True, timeout=(20, 120), allow_redirects=True) as r:
        r.raise_for_status()
        content_type = r.headers.get("Content-Type", "").lower()
        if "text/html" in content_type:
            raise ValueError("આ Direct Video URL નથી; આ વેબપેજ લાગે છે. VDB Page Link વિકલ્પ અજમાવો.")
        total = 0
        max_bytes = 300 * 1024 * 1024
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("Video 300 MB કરતાં મોટો છે. નાનો વીડિયો અથવા Upload વિકલ્પ વાપરો.")
                    f.write(chunk)
    if os.path.getsize(out_path) < 1024:
        raise ValueError("Video download ખાલી અથવા અધૂરો છે.")

def download_youtube_video(url: str, out_path: str):
    # yt-dlp downloads only videos that are publicly accessible to the user.
    output_template = out_path.rsplit(".", 1)[0] + ".%(ext)s"
    cmd = [
        sys.executable, "-m", "yt_dlp",
        "--no-playlist", "--max-filesize", "300M",
        "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
        "--merge-output-format", "mp4",
        "-o", output_template, url
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "Unknown download error")[-1200:]
        raise ValueError("YouTube વીડિયો મેળવી શકાયો નથી. Public/accessible link ચકાસો. વિગતો: " + detail)
    candidates = [f for f in os.listdir(os.path.dirname(out_path)) if f.startswith(os.path.basename(out_path).rsplit(".",1)[0])]
    if not candidates:
        raise ValueError("YouTube પરથી video file મળી નથી.")
    found = os.path.join(os.path.dirname(out_path), candidates[0])
    if found != out_path:
        os.replace(found, out_path)

def get_frames(video_path: str, count: int = 8):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError("Video ખોલી શકાયો નથી. MP4/MOV/AVI/WEBM ફાઇલ અજમાવો.")
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if total_frames <= 0:
        cap.release()
        raise ValueError("Video માંથી frames વાંચી શકાતા નથી.")
    positions = [int(i * max(total_frames - 1, 0) / max(count - 1, 1)) for i in range(count)]
    frames = []
    for pos in positions:
        cap.set(cv2.CAP_PROP_POS_FRAMES, pos)
        ok, frame = cap.read()
        if ok:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w = frame.shape[:2]
            scale = min(1.0, 1200 / max(h, w))
            if scale < 1:
                frame = cv2.resize(frame, (int(w*scale), int(h*scale)))
            ok, encoded = cv2.imencode(".jpg", cv2.cvtColor(frame, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 82])
            if ok:
                frames.append(base64.b64encode(encoded.tobytes()).decode("utf-8"))
    cap.release()
    if not frames:
        raise ValueError("Video માંથી કોઈ frame મેળવી શકાયો નથી.")
    return frames

def analyze_frames(frames, api_key, model):
    content = [{
        "type": "input_text",
        "text": (
            "Analyze these frames from a diamond video. Return cautious visual observations only. "
            "Do not claim certified grading. Estimate visible shape and apparent appearance where possible. "
            "Carat cannot be reliably determined without calibrated scale; color and clarity cannot be certified "
            "from video. Return valid JSON with keys: Shape, Carat, Color, Clarity, Confidence, Observations, Limitations. "
            "For unknown values write 'Unable to determine'."
        )
    }]
    for frame in frames:
        content.append({"type": "input_image", "image_url": "data:image/jpeg;base64," + frame, "detail": "high"})
    payload = {
        "model": model,
        "input": [{"role": "user", "content": content}],
        "max_output_tokens": 900
    }
    response = requests.post(
        "https://api.openai.com/v1/responses",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=payload,
        timeout=120
    )
    if not response.ok:
        raise ValueError(f"OpenAI API error ({response.status_code}): {response.text[:1200]}")
    data = response.json()
    output_text = ""
    for item in data.get("output", []):
        for part in item.get("content", []):
            if part.get("type") in ("output_text", "text"):
                output_text += part.get("text", "")
    if not output_text:
        raise ValueError("AI તરફથી કોઈ લખાણ મળ્યું નથી.")
    cleaned = output_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return {"AI Response": output_text, "Limitations": "Response was not valid JSON; review the text manually."}

with st.sidebar:
    st.header("⚙️ Settings")
    api_key = st.text_input("OpenAI API Key", type="password", help="તમારી API key અહીં જ દાખલ કરો. તેને કોઈની સાથે શેર ન કરો.")
    model = st.selectbox("AI Model", ["gpt-4.1-mini", "gpt-4.1"], index=0)
    st.caption("API usage may incur charges on your OpenAI account.")

st.subheader("1. Video source પસંદ કરો")
source = st.radio(
    "Input method",
    ["Upload Video", "Direct MP4 Video Link", "YouTube Video Link", "VDB Diamond Page Link"],
    horizontal=False
)

uploaded_file = None
video_url = ""
if source == "Upload Video":
    uploaded_file = st.file_uploader("Diamond video upload કરો", type=["mp4", "mov", "avi", "m4v", "webm"])
elif source == "Direct MP4 Video Link":
    video_url = st.text_input("Direct video URL paste કરો", placeholder="https://example.com/diamond-video.mp4")
elif source == "YouTube Video Link":
    video_url = st.text_input("YouTube URL paste કરો", placeholder="https://www.youtube.com/watch?v=...")
elif source == "VDB Diamond Page Link":
    video_url = st.text_input("VDB diamond/page URL paste કરો", placeholder="https://...")
    st.info("VDB page જો Login અથવા permission પાછળ હોય તો આ app તેને bypass નહીં કરે. Public page માં video source ઉપલબ્ધ હોય ત્યારે જ link scan થશે.")

scan = st.button("🔍 SCAN DIAMOND NOW", type="primary", use_container_width=True)

if scan:
    if not api_key:
        st.error("પહેલા Sidebar માં OpenAI API Key દાખલ કરો.")
    elif source == "Upload Video" and uploaded_file is None:
        st.error("પહેલા video upload કરો.")
    elif source != "Upload Video" and not video_url.strip():
        st.error("પહેલા link paste કરો.")
    else:
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                video_path = os.path.join(temp_dir, "input_video.mp4")
                with st.spinner("Video તૈયાર થઈ રહ્યો છે..."):
                    if source == "Upload Video":
                        with open(video_path, "wb") as f:
                            f.write(uploaded_file.getbuffer())
                    elif source == "Direct MP4 Video Link":
                        download_direct_video(video_url.strip(), video_path)
                    elif source == "YouTube Video Link":
                        download_youtube_video(video_url.strip(), video_path)
                    else:
                        public_video_url = extract_video_url_from_page(video_url.strip())
                        download_direct_video(public_video_url, video_path)

                with st.spinner("Video frames વાંચી રહ્યા છીએ..."):
                    frames = get_frames(video_path, count=8)

                with st.spinner("AI diamond analysis કરી રહ્યું છે..."):
                    result = analyze_frames(frames, api_key, model)

            st.success("Scan પૂર્ણ થયું!")
            st.subheader("💎 Diamond Analysis")
            if isinstance(result, dict):
                for key, value in result.items():
                    st.markdown(f"**{key}:** {value}")
            else:
                st.write(result)
            st.download_button(
                "⬇️ Download JSON Report",
                data=json.dumps(result, indent=2, ensure_ascii=False),
                file_name="diamond_scan_report.json",
                mime="application/json"
            )
            st.warning(
                "આ માત્ર video પરથી AI visual estimate છે. આ GIA/IGI અથવા અન્ય gemological lab નું certified grading નથી. "
                "Carat માટે calibrated scale અને Color/Clarity માટે યોગ્ય gemological inspection જરૂરી છે."
            )
        except Exception as e:
            st.error(str(e))

st.divider()
st.caption("DIAMOND AI SCANNER • Visual screening only • Private/login-protected VDB pages may require manual video upload.")
