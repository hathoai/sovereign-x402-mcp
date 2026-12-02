FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY sovereign_x402_mcp ./sovereign_x402_mcp

RUN pip install --no-cache-dir .

ENTRYPOINT ["sovereign-x402-mcp"]
