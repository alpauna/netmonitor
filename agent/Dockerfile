FROM golang:1.22-alpine AS wireguard-go-build
RUN apk add --no-cache git
RUN go install golang.zx2c4.com/wireguard/wireguard-go@latest

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
        wireguard-tools iproute2 iptables iperf3 iputils-ping \
    && rm -rf /var/lib/apt/lists/*
COPY --from=wireguard-go-build /go/bin/wireguard-go /usr/local/bin/wireguard-go

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agent.py .
COPY wg-up.sh /usr/local/bin/wg-up.sh
RUN chmod +x /usr/local/bin/wg-up.sh

ENTRYPOINT ["/usr/local/bin/wg-up.sh"]
CMD ["python", "agent.py"]
