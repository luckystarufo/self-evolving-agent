FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

# Install the agent package for import access during tests
COPY pyproject.toml .
RUN pip install --no-cache-dir pydantic pydantic-settings anthropic pytest

# Copy project files
COPY . .

# Default: run pytest
CMD ["pytest", "tests/", "-v", "--tb=short"]
