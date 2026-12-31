FROM python:3.12-slim

WORKDIR /app
COPY artexpit ./artexpit
COPY tools ./tools

# Addresses are parameters (see .env.example). The server only ever needs the
# operator *public* key; the private key stays offline on the operator machine.
ENV ARTEXPIT_HOST=0.0.0.0 \
    ARTEXPIT_PORT=18010 \
    OPERATOR_PUBKEY=/keys/operator-pub.pem \
    ARTEXPIT_STATE=/state

VOLUME ["/state"]
EXPOSE 18010

CMD ["python3", "-u", "-m", "artexpit.server"]
