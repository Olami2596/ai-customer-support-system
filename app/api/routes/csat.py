import html

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from app.schemas.csat import (
    CSATSubmissionRequest,
    CSATSubmissionResponse,
    CSATSummaryResponse,
)
from app.services.csat_service import CSATError, CSATService
from app.core.security import require_support_agent

router = APIRouter(tags=["Customer Satisfaction"])


def get_csat_service() -> CSATService:
    return CSATService()


@router.get("/csat/form", response_class=HTMLResponse)
def csat_form(token: str):
    safe_token = html.escape(token, quote=True)

    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>NexaFlow Customer Satisfaction</title>
      <style>
        body {{
          font-family: Arial, sans-serif;
          max-width: 560px;
          margin: 60px auto;
          padding: 24px;
          line-height: 1.6;
        }}
        select, textarea, button {{
          width: 100%;
          padding: 12px;
          margin: 10px 0 18px;
          box-sizing: border-box;
        }}
        button {{
          cursor: pointer;
          background: #2457d6;
          color: white;
          border: 0;
          border-radius: 6px;
        }}
      </style>
    </head>
    <body>
      <h2>How was your support experience?</h2>
      <p>Please rate your recent interaction with NexaFlow Support.</p>

      <form id="csat-form">
        <label for="rating">Your rating</label>
        <select id="rating" required>
          <option value="">Select a rating</option>
          <option value="5">5 - Very satisfied</option>
          <option value="4">4 - Satisfied</option>
          <option value="3">3 - Neutral</option>
          <option value="2">2 - Dissatisfied</option>
          <option value="1">1 - Very dissatisfied</option>
        </select>

        <label for="feedback">Additional feedback (optional)</label>
        <textarea id="feedback" maxlength="3000" rows="5"></textarea>

        <button type="submit">Submit feedback</button>
      </form>

      <p id="result" role="status"></p>

      <script>
        const token = "{safe_token}";
        const form = document.getElementById("csat-form");
        const result = document.getElementById("result");

        form.addEventListener("submit", async (event) => {{
          event.preventDefault();

          const rating = Number(
            document.getElementById("rating").value
          );

          const feedback = document.getElementById("feedback").value;

          if (!rating) {{
            result.textContent = "Please select a rating.";
            return;
          }}

          try {{
            const response = await fetch("/api/v1/csat/submit", {{
              method: "POST",
              headers: {{
                "Content-Type": "application/json"
              }},
              body: JSON.stringify({{
                token,
                rating,
                feedback
              }})
            }});

            const data = await response.json();

            if (!response.ok) {{
              throw new Error(data.detail || "Submission failed.");
            }}

            form.style.display = "none";
            result.textContent = data.message;
          }} catch (error) {{
            result.textContent = error.message;
          }}
        }});
      </script>
    </body>
    </html>
    """


@router.post(
    "/csat/submit",
    response_model=CSATSubmissionResponse,
)
def submit_csat(
    request: CSATSubmissionRequest,
    service: CSATService = Depends(get_csat_service),
):
    try:
        return service.submit_response(
            token=request.token,
            rating=request.rating,
            feedback=request.feedback,
        )

    except CSATError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc


@router.get(
    "/csat/summary",
    response_model=CSATSummaryResponse,
    dependencies=[Depends(require_support_agent)],
)
def csat_summary(
    service: CSATService = Depends(get_csat_service),
):
    try:
        return service.get_summary()

    except CSATError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
