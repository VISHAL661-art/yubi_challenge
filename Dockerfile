FROM python:3.12.7-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Runs the invariant test-suite, then the 50-client / 2-year simulation.
CMD ["sh", "-c", "python -m pytest && python -m apms.cli run --out /app/out"]
