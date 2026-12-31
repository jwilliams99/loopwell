# Pinned minimal Python runtime. Keep the app root-owned and the state volume writable.
FROM cgr.dev/chainguard/python@sha256:07604424bf6426df2ad2f71f054ffa896a2a3a5a030a90cbcb6e79d1ae787b86
USER 65532:65532
WORKDIR /state

USER 0:0
WORKDIR /app
COPY artexpit ./artexpit
COPY tools ./tools

# Addresses are parameters (see .env.example). The server only ever needs the
# operator *public* key; the private key stays offline on the operator machine.
ENV ARTEXPIT_HOST=0.0.0.0 \
    ARTEXPIT_PORT=18010 \
    OPERATOR_PUBKEY=/keys/operator-pub.pem \
    ARTEXPIT_STATE=/state

USER 65532:65532
VOLUME ["/state"]
EXPOSE 18010

ENTRYPOINT []
CMD ["python3", "-B", "-u", "-m", "artexpit.server"]
