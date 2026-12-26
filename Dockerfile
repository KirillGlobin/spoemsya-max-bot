FROM python:3.14-slim
WORKDIR /app
COPY pyproject.toml .
COPY music_core/ music_core/
COPY max_gifts/ max_gifts/
RUN pip install --no-cache-dir .
USER 10001
CMD ["uvicorn", "max_gifts.server:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
