# Diamond AI Scanner

A Streamlit application that extracts representative frames from an uploaded diamond video
and asks an OpenAI vision model for a cautious visual analysis.

## Requirements
- Python 3.10 or newer
- An OpenAI API key with API access and billing configured
- Internet connection

## Run on Windows
1. Install Python from https://www.python.org/downloads/
2. Extract this ZIP file.
3. Open Command Prompt in the extracted `diamond_ai_scanner` folder.
4. Run:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   streamlit run app.py
   ```

5. The app opens in your browser. Paste your OpenAI API key into the sidebar.
6. Upload an MP4/MOV/AVI/M4V/WEBM diamond video and click **SCAN DIAMOND NOW**.

## Important
- Keep your API key private. Do not put it in source code or share screenshots containing it.
- API calls may incur charges.
- Carat cannot be reliably inferred from an ordinary video without a calibrated size reference.
- Color and clarity are visual estimates only. This app is not a GIA/IGI-certified grading system.
- This starter version supports video upload. It intentionally does not download arbitrary URLs.
