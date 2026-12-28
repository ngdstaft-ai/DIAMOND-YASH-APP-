import os
import tempfile
import cv2
import numpy as np
import requests
import streamlit as st


def download_mp4_to_temp(url: str, timeout: int = 30) -> str | None:
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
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


def analyze_video_local(video_path: str, sample_frames: int = 16) -> dict:
    cap = cv2.VideoCapture(video_path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

    indices = (
        np.linspace(0, max(total - 1, 0), min(sample_frames, total), dtype=int)
        if total > 0
        else []
    )

    sharpness, brightness, contrast, frames = [], [], [], []

    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharpness.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
        brightness.append(float(gray.mean()))
        contrast.append(float(gray.std()))
        frames.append(frame)

    cap.release()

    avg_sharp = float(np.mean(sharpness)) if sharpness else 0.0
    avg_bright = float(np.mean(brightness)) if brightness else 0.0
    avg_contrast = float(np.mean(contrast)) if contrast else 0.0

    # Simple stability/flicker check across sampled frames
    diffs = []
    for i in range(1, len(frames)):
        g1 = cv2.cvtColor(frames[i - 1], cv2.COLOR_BGR2GRAY)
        g2 = cv2.cvtColor(frames[i], cv2.COLOR_BGR2GRAY)
        diffs.append(float(np.mean(np.abs(g1.astype(float) - g2.astype(float)))))
    avg_motion = float(np.mean(diffs)) if diffs else 0.0

    notes = []
    notes.append("Sharpness સારી છે." if avg_sharp >= 80 else "Video soft/blur છે; focus ચેક કરો.")
    if avg_bright < 45:
        notes.append("Lighting ઓછી છે.")
    elif avg_bright > 220:
        notes.append("Glare/over-exposure વધારે છે.")
    else:
        notes.append("Lighting balanced છે.")

    return {
        "resolution": f"{width}x{height}",
        "fps": round(fps, 2),
        "frames_sampled": len(frames),
        "sharpness_var": round(avg_sharp, 2),
        "brightness": round(avg_bright, 2),
        "contrast": round(avg_contrast, 2),
        "rotation_motion": round(avg_motion, 2),
        "notes": notes,
        "preview": frames[len(frames) // 2] if frames else None,
    }


st.set_page_config(page_title="DIAMOND AI SCANNER (No API)", layout="wide")
st.title("DIAMOND AI SCANNER")
st.caption("100% Local mode — No OpenAI API key or billing required.")

method = st.radio(
    "1. Video source પસંદ કરો",
    ["Upload Video", "Direct MP4 Video Link"],
    index=1,
)

video_path = None
if method == "Upload Video":
    uploaded = st.file_uploader("Video upload કરો", type=["mp4", "webm", "mov"])
    if uploaded:
        fd, video_path = tempfile.mkstemp(suffix=".mp4")
        with os.fdopen(fd, "wb") as f:
            f.write(uploaded.getbuffer())
else:
    mp4_url = st.text_input(
        "Direct video URL paste કરો",
        value="https://video.diamonds360.in/video/VDRC26032858659_video_1.mp4",
    )

if st.button("SCAN DIAMOND NOW", type="primary"):
    if method == "Direct MP4 Video Link":
        with st.spinner("Video download થઈ રહ્યું છે..."):
            video_path = download_mp4_to_temp(mp4_url)

    if not video_path:
        st.error("Video load/download થઈ શક્યું નથી.")
    else:
        with st.spinner("Local visual screening ચાલી રહ્યું છે..."):
            report = analyze_video_local(video_path)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Resolution", report["resolution"])
        c2.metric("Sharpness", report["sharpness_var"])
        c3.metric("Brightness", report["brightness"])
        c4.metric("Contrast", report["contrast"])

        if report["preview"] is not None:
            rgb = cv2.cvtColor(report["preview"], cv2.COLOR_BGR2RGB)
            st.image(rgb, caption="Sampled Mid Frame", use_container_width=True)

        st.subheader("Screening Notes")
        for n in report["notes"]:
            st.write(f"- {n}")
