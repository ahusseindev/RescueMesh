"""FastAPI engine (optional if Streamlit calls the model directly).  OWNER: UI / Core"""
from fastapi import FastAPI
app = FastAPI(title="RescueMesh")

@app.get("/health")
def health():
    return {"ok": True}
# TODO: POST /report, POST /step, GET /state, GET /messages
