# AI Medicine Label Assistant

A Streamlit reader for printed medicine packages. Upload a photo, use a camera or search by name or hyphenated US NDC. Choose the matching strength, form and labeler, then confirm the package to open its US label. Products sold outside the US may be absent. Two illustrated practice packages use bundled public label snapshots and work offline.

For small print, turn on **Select the label area** after uploading or taking a photo. Move and resize the box around the medicine name and strength, then click **Read package text**. Compare the recognized words with the strip before choosing a search term.

## Run on Windows

Open PowerShell in the project folder with Python 3.11 or 3.12 installed.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Install Tesseract OCR and make `tesseract.exe` available on PATH for scanning. Streamlit Community Cloud reads `packages.txt`. Camera capture requires browser permission. Photos are processed in memory on the app server. Only the lookup term is sent to openFDA. The schedule is session-only and supports CSV export.

The directory lists candidate US products. The reader only opens a label for the confirmed product NDC and links to its source. Source text can cover multiple strengths. The warning boxes contain all returned warning paragraphs and can be scrolled. Ask a pharmacist about individual treatment and dosing questions.

The uses preview displays a complete source paragraph. With an optional `GROQ_API_KEY`, Groq can select a paragraph index from public use text when several paragraphs are available. Invalid responses fall back to the first paragraph. Raw model prose is never displayed. `GROQ_MODEL` can override the default model.

Run the offline checks with `python -m unittest discover -s tests`.
