FROM python:3.12-slim AS build

WORKDIR /build
COPY pyproject.toml README.md LICENSE shell.py ./
COPY src/ src/
RUN python -m venv /opt/omi \
    && /opt/omi/bin/python -m pip install --no-cache-dir --no-deps .

FROM python:3.12-slim

ENV PATH="/opt/omi/bin:$PATH" \
    PYTHONUNBUFFERED=1

COPY --from=build /opt/omi /opt/omi
RUN useradd --create-home --uid 10001 omi \
    && install -d -o omi -g omi /app

WORKDIR /app
USER omi
ENTRYPOINT ["omi"]
