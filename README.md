# DIAMOND AI SCANNER — Updated

This version supports:
- Upload Video
- Direct MP4/MOV/WEBM video URL
- Publicly accessible YouTube video URL (via yt-dlp)
- Public VDB/page URL when the page exposes a direct video URL

## Deploy on Streamlit Community Cloud
1. Replace the repository's `app.py` with this updated `app.py`.
2. Replace `requirements.txt` with the included file.
3. Commit the changes to GitHub.
4. In Streamlit Cloud, open your app and it should rebuild automatically.

## Important limitations
- YouTube videos must be accessible to the downloader. Private, age-restricted, DRM-protected, or otherwise blocked videos may fail.
- VDB pages that require login, cookies, permissions, or protected APIs cannot be bypassed. If the VDB page does not expose a public video URL, download the video yourself and use Upload Video.
- OpenAI API key is entered in the app sidebar. Do not put it in GitHub code or share it with anyone.
- AI output is only a visual estimate, not GIA/IGI certification. Carat cannot be reliably measured without a calibrated scale.
