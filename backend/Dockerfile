FROM python:3.11-slim

WORKDIR /app

# Create a non-root user (Hugging Face Spaces runs containers as uid 1000).
RUN useradd -m -u 1000 user

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user:user . .

USER user

EXPOSE 7860

# Single worker: avoids blocking/state issues with in-process MCP self-calls on free tier.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860", "--workers", "1"]
