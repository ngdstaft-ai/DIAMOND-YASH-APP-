import os
import re
import tempfile
from urllib.parse import urljoin
import cv2
import numpy as np
import requests
import streamlit as st
from bs4 import BeautifulSoup

VIDEO_EXT_RE = re.compile(
    r"https?://[^\s\"'<>]+\.(?:mp4|webm|m3u8)(?:\?[^\s\"'<>]*)?", re.I
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}


def extract_video_url_from_html(html: str, base_url: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select("video, video source"):
        src = tag.get("src")
        if src:
            return urljoin(base_url, src)
    for iframe in soup.select("iframe"):
        src = iframe.get("src")
        if src and re.search(r"\.(mp4|webm|m3u8)", src, re.I):
            return urljoin(base_url, src)
    m = VIDEO_EXT_RE.search(html)
    return m.group(0) if m else None


def resolve_vdb_url(page_url: str, timeout: int = 20) -> str | None:
    try:
        r = requests.get(page_url, headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        return extract_video_url_from_html(r.text, r.url)
    except Exception:
        return None


def download_to_temp(url: str, referer: str = "", timeout: int = 30) -> str | None:
    headers = {**HEADERS, **({"Referer": referer} if referer else {})}
    try:
        with requests.get(url, headers=headers, stream=True, timeout=timeout) as r:
            r.raise_for_status()
            fd, path = tempfile.mkstemp(suffix=".mp4")
            with os.fdopen(fd, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
            return path
    except Exception:
        return None


def local_scan(video_path: str, sample_frames: int = 16) -> dict:
    cap = cv2.VideoCapture(video_path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

    indices = (
        np.linspace(0, max(total - 1, 0), min(sample_frames, total), dtype=int)
        if total > 0
        else []
    )
    sharp, bright, contrast, frames = [], [], [], []
    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharp.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
        bright.append(float(gray.mean()))
        contrast.append(float(gray.std()))
        frames.append(frame)
    cap.release()

    avg_sharp = float(np.mean(sharp)) if sharp else 0.0
    avg_bright = float(np.mean(bright)) if bright else 0.0
    avg_contrast = float(np.mean(contrast)) if contrast else 0.0

    notes = [
        "Sharpness સારી છે." if avg_sharp >= 80 else "Focus soft/blur લાગે છે.",
        "Lighting balanced છે."
        if 45 <= avg_bright <= 220
        else ("Lighting dark છે." if avg_bright < 45 else "Glare/over-exposure વધારે છે."),
    ]
    return {
        "resolution": f"{w}x{h}",
        "fps": round(fps, 2),
        "frames_sampled": len(frames),
        "sharpness_var": round(avg_sharp, 2),
        "brightness": round(avg_bright, 2),
        "contrast": round(avg_contrast, 2),
        "notes": notes,
        "preview": frames[len(frames) // 2] if frames else None,
    }


st.set_page_config(page_title="DIAMOND AI SCANNER", layout="wide")

with st.sidebar:
    st.header("Settings")
    mode = st.radio("Scan Mode", ["Free Local (No API)", "OpenAI API (Optional)"])
    api_key = st.text_input("OpenAI API Key", type="password") if mode == "OpenAI API (Optional)" else ""
    model = st.selectbox("AI Model", ["gpt-4.1-mini", "gpt-4.1"])

st.title("DIAMOND AI SCANNER")
st.caption("Upload a diamond video or paste a supported video/page link.")

method = st.radio(
    "1. Video source પસંદ કરો",
    ["Upload Video", "Direct MP4 Video Link", "VDB Diamond Page Link"],
)

video_path = None
source_url = ""

if method == "Upload Video":
    up = st.file_uploader("Video upload કરો", type=["mp4", "webm", "mov"])
    if up:
        fd, video_path = tempfile.mkstemp(suffix=".mp4")
        with os.fdopen(fd, "wb") as f:
            f.write(up.getbuffer())
elif method == "Direct MP4 Video Link":
    source_url = st.text_input("Direct MP4 URL paste કરો")
else:
    source_url = st.text_input("VDB page URL paste કરો")

if st.button("SCAN DIAMOND NOW", type="primary"):
    if method == "Direct MP4 Video Link":
        if not source_url.strip():
            st.error("MP4 URL નાખો.")
            st.stop()
        with st.spinner("MP4 download થઈ રહ્યું છે..."):
            video_path = download_to_temp(source_url.strip(), referer=source_url.strip())
    elif method == "VDB Diamond Page Link":
        if not source_url.strip():
            st.error("VDB URL નાખો.")
            st.stop()
        with st.spinner("VDB page માંથી video શોધી રહ્યા છીએ..."):
            mp4 = resolve_vdb_url(source_url.strip())
            if mp4:
                video_path = download_to_temp(mp4, referer=source_url.strip())

    if not video_path:
        st.error("Video load/download થઈ શક્યું નથી (login/timeout હોઈ શકે). Upload Video વાપરો.")
        st.stop()

    if mode == "OpenAI API (Optional)" and api_key.strip():
        st.info("OpenAI scan logic અહીં જોડો; quota/error આવે તો Free Local mode વાપરો.")
    else:
        report = local_scan(video_path)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Resolution", report["resolution"])
        c2.metric("Sharpness", report["sharpness_var"])
        c3.metric("Brightness", report["brightness"])
        c4.metric("Contrast", report["contrast"])
        if report["preview"] is not None:
            st.image(cv2.cvtColor(report["preview"], cv2.COLOR_BGR2RGB), use_container_width=True)
        for n in report["notes"]:
            st.write(f"- {n}")
import os
import re
import tempfile
from urllib.parse import urljoin
import cv2
import numpy as np
import requests
import streamlit as st
from bs4 import BeautifulSoup

VIDEO_EXT_RE = re.compile(
    r"https?://[^\s\"'<>]+\.(?:mp4|webm|m3u8)(?:\?[^\s\"'<>]*)?", re.I
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}


def fetch_page_html(url: str, timeout: int = 15) -> str:
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        return r.text
    except Exception:
        return ""


def extract_video_url_from_html(html: str, base_url: str) -> str | None:
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select("video, video source"):
        src = tag.get("src")
        if src:
            return urljoin(base_url, src)
    for iframe in soup.select("iframe"):
        src = iframe.get("src")
        if src and re.search(r"\.(mp4|webm|m3u8)", src, re.I):
            return urljoin(base_url, src)
    m = VIDEO_EXT_RE.search(html)
    return m.group(0) if m else None


def download_to_temp(url: str, referer: str = "", timeout: int = 25) -> str | None:
    headers = {**HEADERS, **({"Referer": referer} if referer else {})}
    try:
        with requests.get(url, headers=headers, stream=True, timeout=timeout) as r:
            r.raise_for_status()
            fd, path = tempfile.mkstemp(suffix=".mp4")
            with os.fdopen(fd, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
            return path
    except Exception:
        return None


def analyze_video_metrics(video_path: str, sample_frames: int = 12) -> dict:
    cap = cv2.VideoCapture(video_path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

    indices = (
        np.linspace(0, max(total - 1, 0), min(sample_frames, total), dtype=int)
        if total > 0
        else []
    )
    sharp, bright, preview = [], [], None
    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        if preview is None and idx >= (indices[len(indices) // 2] if len(indices) else 0):
            preview = frame
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharp.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
        bright.append(float(gray.mean()))
    cap.release()

    return {
        "resolution": f"{w}x{h}",
        "sharpness": round(float(np.mean(sharp)), 1) if sharp else 0.0,
        "brightness": round(float(np.mean(bright)), 1) if bright else 0.0,
        "preview": preview,
    }


def extract_diamond_row(url: str, html: str, metrics: dict | None) -> dict:
    blob = f"{url} {html}"

    shape_m = re.search(
        r"\b(round|princess|emerald|oval|pear|cushion|marquise|radiant|heart|asscher)\b",
        blob,
        re.I,
    )
    carat_m = re.search(
        r"(?:carat|ct|weight|size)[=:%_\-\s\"']+([0-5]?\.\d{1,2}|\d{1,2}\.\d{2})",
        blob,
        re.I,
    )
    color_m = re.search(
        r"(?:color|col|grade)[=:%_\-\s\"']+([DEFGHJKLMN])\b",
        blob,
        re.I,
    )
    clarity_m = re.search(
        r"(?:clarity|clar)[=:%_\-\s\"']+(FL|IF|VVS1|VVS2|VS1|VS2|SI1|SI2|I1|I2|I3)\b",
        blob,
        re.I,
    )

    # Video metrics mathi cautious visual estimate (API vagar)
    est_col = "Est. G-J"
    est_clarity = "Est. VS-SI"
    if metrics:
        b = metrics["brightness"]
        s = metrics["sharpness"]
        if b > 195:
            est_col = "Est. D-F"
        elif b < 90:
            est_col = "Est. K-M"
        if s > 220:
            est_clarity = "Est. VVS-VS"
        elif s < 70:
            est_clarity = "Est. SI-I"

    return {
        "Shape": shape_m.group(1).title() if shape_m else "Round (Est.)",
        "Carat": carat_m.group(1) if carat_m else "N/A",
        "Col": color_m.group(1).upper() if color_m else est_col,
        "Clarity": clarity_m.group(1).upper() if clarity_m else est_clarity,
    }


st.set_page_config(page_title="DIAMOND SCANNER", layout="wide")
st.title("DIAMOND SCANNER")
st.caption("Link paste કરો અને Shape, Carat, Col, Clarity table જુઓ (No API Key).")

link = st.text_input(
    "Video / Page Link paste કરો",
    placeholder="https://.../diamond.mp4 અથવા https://.../viewer.html",
)

if st.button("SCAN DIAMOND NOW", type="primary"):
    link = link.strip()
    if not link:
        st.error("પહેલા link paste કરો.")
        st.stop()

    html = ""
    video_path = None

    with st.spinner("Link check થઈ રહ્યું છે..."):
        if re.search(r"\.(mp4|webm|m3u8)(\?|$)", link, re.I):
            video_path = download_to_temp(link, referer=link)
        else:
            html = fetch_page_html(link)
            video_url = extract_video_url_from_html(html, link)
            if video_url:
                video_path = download_to_temp(video_url, referer=link)

    metrics = analyze_video_metrics(video_path) if video_path else None
    row = extract_diamond_row(link, html, metrics)

    st.subheader("Result")
    st.table([row])

    if metrics:
        c1, c2, c3 = st.columns(3)
        c1.metric("Resolution", metrics["resolution"])
        c2.metric("Sharpness", metrics["sharpness"])
        c3.metric("Brightness", metrics["brightness"])
        if metrics["preview"] is not None:
            st.image(cv2.cvtColor(metrics["preview"], cv2.COLOR_BGR2RGB), use_container_width=True)
    else:
      
