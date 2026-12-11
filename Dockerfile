# Gym Planner – Streamlit app with user accounts (see docs/AWS_DEPLOY.md)
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    GYM_USERS_DIR=/data/users

WORKDIR /app

# dependencies first (cached as long as pyproject.toml does not change)
COPY pyproject.toml README.md ./
COPY gym_schedule ./gym_schedule
RUN pip install .

COPY . .

RUN useradd --create-home --uid 1000 gym && mkdir -p /data/users && chown -R gym:gym /data /app
USER gym

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"

CMD ["streamlit", "run", "app/streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0", \
     "--server.headless=true", "--browser.gatherUsageStats=false"]
