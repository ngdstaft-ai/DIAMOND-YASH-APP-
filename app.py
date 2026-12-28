import os
import json
import base64
import tempfile
import re
from pathlib import Path

import cv2
import streamlit as st
from openai import OpenAI

st.set_page_config(
    page_title="Diamond AI Scanner",
    page_icon="💎",
    layout="wide",
)

st.markdown("""
<style>
    .main {background: #f7f8fc;}
    .hero {
        padding: 1.4rem 1.6rem;
        border-radius: 18px;
        background: linear-gradient(120deg, #101827, #263b59);
        color: white;
        margin-bottom: 1rem;
    }
    .hero h1 {margin: 0; color: white;}
    .hero p {margin: .45rem 0 0; color: #dce7f5;}
    div[data-testid="stMetric"] {
        background: white; padding: 16px; border-radius: 14px;
        border: 1px solid #e7eaf0;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="hero">
  <h1>💎 DIAMOND AI SCANNER</h1>
  <p>AI-assisted visual analysis of diamond videos</p>
</div>
""", unsafe_allow_html=True)

st.info(
    "Upload a clear, well-lit diamond video. Results are visual estimates only; "
    "this app does not provide GIA/IGI certification or laboratory grading."
)

with st.sidebar:
    st.header("Settings")
    api_key = st.text_input(
        "OpenAI API key",
        type="password",
        help="Your key is used only for this app session. Do not share it.",
    )
    model = st.selectbox(
        "Vision model",
        ["gpt-4.1-mini", "gpt-4.1"],
        index=0,
    )
    st.caption("API usage may incur charges on your OpenAI account.")

uploaded = st.file_uploader(
    "Upload diamond video",
    type=["mp4", "mov", "avi", "m4v", "webm"],
)

def extract_frames(video_bytes, suffix, frame_count=8):
    temp_path = None
    cap = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(video_bytes)
            temp_path = tmp.name

        cap = cv2.VideoCapture(temp_path)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if total <= 0:
            raise ValueError("The video could not be read. Try another MP4/MOV file.")

        frames = []
        positions = sorted(set(
            int(i * (total - 1) / max(frame_count - 1, 1))
            for i in range(frame_count)
        ))

        for position in positions:
            cap.set(cv2.CAP_PROP_POS_FRAMES, position)
            ok, frame = cap.read()
            if not ok:
                continue

            height, width = frame.shape[:2]
            scale = min(1.0, 1200 / max(height, width))
            if scale < 1:
                frame = cv2.resize(
                    frame,
                    (max(1, int(width * scale)), max(1, int(height * scale))),
                    interpolation=cv2.INTER_AREA,
                )

            ok, buffer = cv2.imencode(
                ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85]
            )
            if ok:
                frames.append(base64.b64encode(buffer.tobytes()).decode("utf-8"))

        if not frames:
            raise ValueError("No readable frames were found in this video.")
        return frames
    finally:
        if cap is not None:
            cap.release()
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

def analyze_diamond(frames, key, model_name):
    client = OpenAI(api_key=key)

    prompt = """
Analyze the supplied frames as a visual diamond-inspection assistant.
Return ONLY valid JSON with exactly these keys:
{
  "Shape": "string",
  "Carat": "string",
  "Color": "string",
  "Clarity": "string",
  "Confidence": "string",
  "Observations": "string",
  "Limitations": "string"
}

Rules:
- Identify shape only when visible; otherwise use "Unknown".
- Do not estimate carat from appearance alone. Unless a calibrated scale or
  known-size reference is clearly visible, return
  "Cannot reliably determine from video".
- Color and clarity are rough visual observations, not grading results.
  Do not state a definitive GIA/IGI grade. Use "Visual estimate only" and
  explain uncertainty where appropriate.
- Mention if lighting, focus, motion blur, reflections, or camera angle
  limit the analysis.
- Never claim certification or laboratory-grade accuracy.
- Keep observations concise.
"""

    content = [{"type": "input_text", "text": prompt}]
    for frame in frames:
        content.append({
            "type": "input_image",
            "image_url": f"data:image/jpeg;base64,{frame}",
        })

    response = client.responses.create(
        model=model_name,
        input=[{"role": "user", "content": content}],
    )

    answer = response.output_text.strip()
    answer = re.sub(r"^```(?:json)?\s*|\s*```$", "", answer, flags=re.I).strip()
    result = json.loads(answer)

    expected = [
        "Shape", "Carat", "Color", "Clarity",
        "Confidence", "Observations", "Limitations",
    ]
    return {key: str(result.get(key, "Unknown")) for key in expected}

if uploaded:
    st.video(uploaded)
    st.caption(f"Selected file: {uploaded.name} · {uploaded.size / (1024 * 1024):.1f} MB")

scan_clicked = st.button(
    "🔍 SCAN DIAMOND NOW",
    type="primary",
    use_container_width=True,
    disabled=uploaded is None,
)

if scan_clicked:
    if not api_key.strip():
        st.error("Enter your OpenAI API key in the sidebar.")
    elif uploaded.size > 200 * 1024 * 1024:
        st.error("Please upload a video smaller than 200 MB.")
    else:
        try:
            suffix = Path(uploaded.name).suffix.lower() or ".mp4"
            with st.spinner("Extracting video frames and analyzing the diamond..."):
                frames = extract_frames(uploaded.getvalue(), suffix)
                result = analyze_diamond(frames, api_key.strip(), model)

            st.success("Analysis complete")
            st.subheader("Diamond scan result")

            col1, col2 = st.columns(2)
            with col1:
                st.metric("SHAPE", result["Shape"])
                st.metric("CARAT", result["Carat"])
            with col2:
                st.metric("COLOR", result["Color"])
                st.metric("CLARITY", result["Clarity"])

            st.divider()
            st.subheader("Scan details")
            st.write("**Confidence:**", result["Confidence"])
            st.write("**Observations:**", result["Observations"])
            st.write("**Limitations:**", result["Limitations"])

            report = {
                "app": "Diamond AI Scanner",
                "file_name": uploaded.name,
                "model": model,
                "result": result,
                "disclaimer": (
                    "AI visual estimate only. Not a certified gemological "
                    "grading report and not a substitute for laboratory testing."
                ),
            }
            st.download_button(
                "⬇️ DOWNLOAD DIAMOND REPORT (JSON)",
                data=json.dumps(report, indent=2, ensure_ascii=False),
                file_name="diamond_report.json",
                mime="application/json",
                use_container_width=True,
            )
        except json.JSONDecodeError:
            st.error("The AI response was not valid JSON. Please try scanning again.")
        except Exception as exc:
            st.error(f"Scan failed: {exc}")

st.divider()
st.caption(
    "DIAMOND AI SCANNER · AI visual estimate only · Not a certified gemological grading system"
)
