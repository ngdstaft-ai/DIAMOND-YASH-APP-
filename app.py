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
    mid_idx = indices[len(indices) // 2] if len(indices) > 0 else 0
    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        if preview is None and idx >= mid_idx:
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
        st.info("Video download/access ન થતાં (login/timeout) ફક્ત link/page text પરથી table બતાવ્યું છે.")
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
        "Carat": carat_m.group(1) if carat_m else "Est. 0.50",
        "Col": color_m.group(1).upper() if color_m else est_col,
        "Clarity": clarity_m.group(1).upper() if clarity_m else est_clarity,
    }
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
    mid_idx = indices[len(indices) // 2] if len(indices) > 0 else 0
    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        if preview is None and idx >= mid_idx:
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
        "Carat": carat_m.group(1) if carat_m else "Est. 0.50",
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
        st.info("Video download/access ન થતાં (login/timeout) ફક્ત link/page text પરથી table બતાવ્યું છે.")
