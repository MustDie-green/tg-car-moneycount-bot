FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# Отдельный слой с зависимостями из pyproject.toml: пересобирается только при их изменении
COPY pyproject.toml .
RUN mkdir -p src/carbot && touch src/carbot/__init__.py \
    && pip install --no-cache-dir . \
    && pip uninstall -y carbot \
    && rm -rf src

COPY . .

# Шрифты лежат в репозитории. Если их нет — картинки не нарисуются,
# и узнать об этом лучше при сборке, а не в рантайме.
RUN test -f assets/fonts/Inter-Regular.ttf || \
    (echo 'Нет шрифтов в assets/fonts. Запусти: python scripts/prepare_fonts.py' && exit 1)

CMD ["python", "-m", "carbot"]
