FROM python:3.12-slim

# DNS nodes use plain modern SSH (no legacy KEX/DSA needed, unlike the
# switches) -- this base image is fine, unlike switch-agent's bullseye base.
RUN apt-get update \
    && apt-get install -y --no-install-recommends openssh-client \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agent.py .

CMD ["python", "agent.py"]
