FROM debian:bullseye-slim

# Same base as the legacy-ssh image already proven against real hardware
# this session: bullseye's OpenSSL 1.1.1 still parses these TP-Link
# switches' non-standard-length DSA host keys and negotiates the legacy
# KEX/cipher/MAC algorithms modern OpenSSH builds have dropped entirely.
RUN apt-get update \
    && apt-get install -y --no-install-recommends openssh-client expect python3 python3-pip \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt
COPY agent.py .

CMD ["python3", "agent.py"]
