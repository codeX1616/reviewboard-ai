from fastapi import FastAPI
from pydantic import BaseModel

from .orchestrator import ReviewBoard, format_markdown


app = FastAPI(title="reviewboard-ai PR Review API")
_board = ReviewBoard()


class DiffReviewRequest(BaseModel):
    diff: str
    include_markdown: bool = True


@app.get("/health")
def health():
    return {"status": "ok", "reviewers": [r.name for r in _board.reviewers]}


@app.get("/reviewers")
def list_reviewers():
    return {"reviewers": [r.name for r in _board.reviewers]}


@app.post("/review")
async def review(req: DiffReviewRequest):
    report = await _board.review_diff(req.diff)
    payload = report.to_dict()
    if req.include_markdown:
        payload["markdown"] = format_markdown(report)
    return payload
