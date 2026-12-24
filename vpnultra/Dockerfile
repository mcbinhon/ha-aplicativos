FROM alpine:3.22
RUN apk add --no-cache python3 wireguard-tools-wg iproute2 tzdata
# porta diferente da 51820 para não brigar com o aplicativo WireGuard, que pode estar na mesma máquina
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 VPNULTRA_VAR=/data VPNULTRA_PORTA=51830
COPY cliente.py iniciar.py servidor.json /app/
CMD ["python3", "/app/iniciar.py"]
