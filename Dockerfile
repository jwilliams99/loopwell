# Pinned minimal Python runtime. Keep the app root-owned and the state volume writable.
FROM cgr.dev/chainguard/python@sha256:eab23edc9a9c42351600f625c2270b784dd114dc90af8f0ae3ec37436f9f6af9 AS runtime

FROM runtime AS packages
USER 0:0
# The base has no pip or shell. Use the audited pip wheel only in this stage.
ADD --checksum=sha256:5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb https://files.pythonhosted.org/packages/81/58/267b69da183283de67d6f1567dca30b7725f556a5a96451a096e426097e4/pip-26.3.1-py3-none-any.whl /pip.whl
COPY requirements.txt /requirements.txt
ENV PYTHONPATH=/pip.whl
RUN ["python3", "-B", "-m", "pip", "--disable-pip-version-check", "install", "--no-cache-dir", "--no-compile", "--require-hashes", "--only-binary=:all:", "--target=/packages", "-r", "/requirements.txt"]

FROM runtime
USER 65532:65532
WORKDIR /state

USER 0:0
WORKDIR /app
COPY --from=packages /packages /app/packages
ENV PYTHONPATH=/app/packages
COPY LICENSE NOTICE NGINX-LICENSE ./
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
