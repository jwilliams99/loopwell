# Pinned minimal Python runtime. Keep the app root-owned and the state volume writable.
FROM cgr.dev/chainguard/python@sha256:eab23edc9a9c42351600f625c2270b784dd114dc90af8f0ae3ec37436f9f6af9 AS runtime

FROM runtime AS packages
USER 0:0
# The base has no pip or shell. Use the audited pip wheel only in this stage.
ADD --checksum=sha256:5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb https://files.pythonhosted.org/packages/81/58/267b69da183283de67d6f1567dca30b7725f556a5a96451a096e426097e4/pip-26.3.1-py3-none-any.whl /pip.whl
COPY requirements.txt /requirements.txt
ENV PYTHONPATH=/pip.whl
RUN ["python3", "-B", "-m", "pip", "--disable-pip-version-check", "install", "--no-cache-dir", "--no-compile", "--require-hashes", "--only-binary=:all:", "--target=/packages", "-r", "/requirements.txt"]

# Build the upstream amalgamation with the base's optional features except FTS5.
# Recheck the flags and the real library path whenever the base changes.
FROM gcc:15-bookworm@sha256:9ca91b05c7b07d2979f16413e8b2cd6ec8a7c80ffca4121ccab0aeba33f90460 AS sqlite
WORKDIR /build
ADD --checksum=sha256:1d9c4569215c99f8e8e1c4a8aa405a89105de45bb1ce010a6bfba9dfa74049e8 https://sqlite.org/2026/sqlite-autoconf-3550000.tar.gz /tmp/sqlite.tar.gz
RUN --network=none tar -xzf /tmp/sqlite.tar.gz --strip-components=1 sqlite-autoconf-3550000/sqlite3.c && \
    gcc -O2 -fPIC -shared -fstack-protector-strong -D_FORTIFY_SOURCE=2 \
        -Wl,-soname,libsqlite3.so.0,-z,relro,-z,now,-z,noexecstack \
        -DSQLITE_DEFAULT_AUTOVACUUM=1 -DSQLITE_ENABLE_COLUMN_METADATA \
        -DSQLITE_ENABLE_DBSTAT_VTAB -DSQLITE_ENABLE_FTS3 -DSQLITE_ENABLE_FTS4 \
        -DSQLITE_ENABLE_FTS3_PARENTHESIS -USQLITE_ENABLE_FTS5 \
        -DSQLITE_ENABLE_GEOPOLY -DSQLITE_ENABLE_MATH_FUNCTIONS \
        -DSQLITE_ENABLE_PERCENTILE -DSQLITE_ENABLE_PREUPDATE_HOOK \
        -DSQLITE_ENABLE_RTREE -DSQLITE_ENABLE_SESSION -DSQLITE_ENABLE_UNLOCK_NOTIFY \
        -DSQLITE_MAX_VARIABLE_NUMBER=250000 -DSQLITE_SECURE_DELETE -DSQLITE_USE_URI=1 \
        sqlite3.c -o libsqlite3.so.3.55.0 -lm -ldl -pthread

FROM runtime AS patched
COPY --from=sqlite --chmod=0755 /build/libsqlite3.so.3.55.0 /usr/lib/libsqlite3.so.3.55.0

# Copy the merged filesystem so the vendor binary is absent even in lower layers.
# Preserve APK records for scanners. The local override is documented in image-review.md.
FROM scratch
COPY --from=patched / /
ENV PATH=/usr/local/sbin:/usr/local/bin:/usr/bin:/usr/sbin:/sbin:/bin \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
LABEL org.opencontainers.image.base.name="cgr.dev/chainguard/python" \
      org.opencontainers.image.base.digest="sha256:eab23edc9a9c42351600f625c2270b784dd114dc90af8f0ae3ec37436f9f6af9" \
      dev.loopwell.sqlite="3.55.0 built from upstream without FTS5"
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
