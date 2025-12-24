from fastapi import FastAPI, UploadFile, File, HTTPException
from models import AnalyzeRequest, AnalyzeResponse
from llm import analyze_deck
from scorecard import load_scorecard_from_excel, set_weights, get_weights
from extract import extract_text_from_file

app = FastAPI(title="VC Prescreener – Scoring MVP")


@app.get("/")
async def root():
    return {"status": "ok", "message": "VC prescreener scoring service is running"}


@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze(request: AnalyzeRequest) -> AnalyzeResponse:
    """
    Takes deck_text (raw text copy/pasted from a pitch deck) and returns
    structured extraction + scoring JSON.
    """
    return await analyze_deck(request.deck_text)

@app.post("/analyze-file", response_model=AnalyzeResponse)
async def analyze_file(file: UploadFile = File(...)) -> AnalyzeResponse:
    """
    Upload a pitch deck file (.pdf or .pptx).
    We extract the text, then run the same LLM-based analysis pipeline.
    """
    try:
        file_bytes = await file.read()
        deck_text = extract_text_from_file(file.filename, file_bytes)
    except ValueError as e:
        # e.g. unsupported file type or too little text extracted
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        # generic fallback, in case something unexpected blows up
        raise HTTPException(status_code=500, detail=f"Error processing file: {e}")

    # Reuse the existing analysis pipeline
    return await analyze_deck(deck_text)

from scorecard import load_scorecard_from_excel, set_weights, set_thesis, get_weights, get_thesis

@app.post("/scorecard/upload")
async def upload_scorecard(file: UploadFile = File(...)):
    filename = file.filename or ""
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Scorecard must be an .xlsx file")

    contents = await file.read()
    tmp_path = "scorecard_uploaded.xlsx"

    try:
        with open(tmp_path, "wb") as f:
            f.write(contents)

        new_weights, thesis = load_scorecard_from_excel(tmp_path)
        set_weights(new_weights)
        set_thesis(thesis)

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to load scorecard: {e}")

    return {
        "status": "ok",
        "weights": get_weights(),
        "thesis": get_thesis(),
    }
