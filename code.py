import os
import re
import tempfile
from urllib.parse import urljoin
import requests
import streamlit as st
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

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
        if src:
            full_src = urljoin(base_url, src)
            if re.search(r"\.(mp4|webm|m3u8)", full_src, re.I):
                return full_src

    match = VIDEO_EXT_RE.search(html)
    if match:
        return match.group(0)
    return None


def resolve_vdb_video_url(page_url: str, timeout: int = 25) -> tuple[str | None, str]:
    # 1. Direct requests check
    try:
        resp = requests.get(page_url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        url = extract_video_url_from_html(resp.text, resp.url)
        if url:
            return url, "HTML/requests"
    except requests.RequestException as exc:
        last_err = str(exc)
    else:
        last_err = "Public video URL not found in HTML"

    # 2. Headless browser fallback for JS/360 viewers
    found_urls: list[str] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(user_agent=HEADERS["User-Agent"])
            page = context.new_page()

            def on_response(response):
                u = response.url
                ct = response.headers.get("content-type", "").lower()
                if re.search(r"\.(mp4|webm|m3u8)(\?|$)", u, re.I) or "video/" in ct:
                    found_urls.append(u)

            page.on("response", on_response)
            page.goto(page_url, wait_until="networkidle", timeout=timeout * 1000)
            page.wait_for_timeout(2000)

            dom_url = extract_video_url_from_html(page.content(), page.url)
            browser.close()
            if dom_url:
                return dom_url, "Playwright DOM"
    except Exception as exc:
        return None, f"{last_err} | Playwright: {exc}"

    if found_urls:
        return found_urls[0], "Playwright network"
    return None, last_err


def download_video_to_temp(video_url: str, referer: str, timeout: int = 30) -> str | None:
    headers = {**HEADERS, "Referer": referer}
    try:
        with requests.get(video_url, headers=headers, stream=True, timeout=timeout) as r:
            r.raise_for_status()
            fd, path = tempfile.mkstemp(suffix=".mp4")
            with os.fdopen(fd, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
            return path
    except requests.RequestException:
        return None


def analyze_diamond_video(video_path: str, api_key: str, model: str) -> str:
    # અહીં તમારા existing OpenAI / video scanning logic ને જોડો
    return f"Video ready for scan: {os.path.basename(video_path)} (model: {model}, key_set: {bool(api_key)})"


st.set_page_config(page_title="DIAMOND AI SCANNER", layout="wide")

with st.sidebar:
    st.header("Settings")
    api_key = st.text_input("OpenAI API Key", type="password")
    model = st.selectbox("AI Model", ["gpt-4.1-mini", "gpt-4o-mini"])

st.title("DIAMOND AI SCANNER")
st.caption("Upload a diamond video or paste a supported video/page link for cautious visual analysis.")

st.subheader("1. Video source પસંદ કરો")
method = st.radio(
    "Input method",
    ["Upload Video", "Direct MP4 Video Link", "YouTube Video Link", "VDB Diamond Page Link"],
    index=3,
)

video_path = None
referer_url = ""

if method == "Upload Video":
    uploaded = st.file_uploader("Diamond video upload કરો", type=["mp4", "webm", "mov"])
    if uploaded:
        fd, video_path = tempfile.mkstemp(suffix=".mp4")
        with os.fdopen(fd, "wb") as f:
            f.write(uploaded.getbuffer())

elif method == "Direct MP4 Video Link":
    mp4_url = st.text_input("Direct MP4 URL paste કરો")
    if mp4_url:
        referer_url = mp4_url

elif method == "YouTube Video Link":
    yt_url = st.text_input("YouTube URL paste કરો")
    if yt_url:
        referer_url = yt_url

else:
    vdb_url = st.text_input(
        "VDB diamond/page URL paste કરો",
        value="https://hd.diamvideo.com/hd/vision360.html?d=134957",
    )
    st.info(
        "VDB page જો Login અથવા permission પાછળ હોય તો આ app તેને bypass નહીં કરે. "
        "Public page માં video source ઉપલબ્ધ હોય ત્યારે જ link scan થશે."
    )

if st.button("SCAN DIAMOND NOW", type="primary"):
    if method == "Upload Video":
        if not video_path:
            st.error("પહેલા video upload કરો.")
        else:
            st.success(analyze_diamond_video(video_path, api_key, model))

    elif method == "Direct MP4 Video Link":
        temp_vid = download_video_to_temp(referer_url, referer=referer_url)
        if temp_vid:
            st.success(analyze_diamond_video(temp_vid, api_key, model))
        else:
            st.error("Direct MP4 download થઈ શક્યું નથી. Upload Video વાપરો.")

    elif method == "VDB Diamond Page Link":
        with st.spinner("VDB page માંથી video શોધી રહ્યા છીએ..."):
            resolved_
