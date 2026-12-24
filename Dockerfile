FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# Each thread can get its own pool of memory, and what's freed there is slow to go back to the system
ENV MALLOC_ARENA_MAX=2
WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
# the demo's list of policies
COPY data/corpus.csv ./data/corpus.csv
# how the demo's grounded check marks an answer
COPY eval/rubric.md ./eval/rubric.md

RUN useradd --system --uid 10001 appuser && mkdir -p uploads && chown appuser uploads
USER appuser

EXPOSE 8000

# Loads secrets from SSM when SSM_PREFIX is set, then execs gunicorn.
# WEB_CONCURRENCY sets the worker count (default 2, sized for a 1 GB instance).
CMD ["python", "-m", "app.entrypoint"]
