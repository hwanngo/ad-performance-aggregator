# Build stage: a standalone CPython managed by uv, plus a virtualenv with the dependencies.
FROM debian:bookworm-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_INSTALL_DIR=/python \
    UV_PYTHON_PREFERENCE=only-managed \
    UV_PROJECT_ENVIRONMENT=/opt/venv

# Drop the parts of CPython this CLI never uses: Tcl/Tk, C headers, docs, the stdlib test
# suite, IDLE, turtle demos and pip.
RUN uv python install 3.15 \
    && cd /python/cpython-3.15.*/ \
    && rm -rf include share lib/pkgconfig lib/itcl* lib/thread* lib/tcl* lib/tk* lib/libtcl* lib/libtk* \
    && cd lib/python3.15 \
    && rm -rf test idlelib tkinter turtledemo ensurepip site-packages/pip* lib-dynload/_tkinter*

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# Runtime stage: distroless (glibc + libstdc++, no shell or package manager), non-root user.
FROM gcr.io/distroless/cc-debian12:nonroot

COPY --from=builder /python /python
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY aggregator.py ./
COPY ad_aggregator ./ad_aggregator

ENTRYPOINT ["python", "aggregator.py"]
CMD ["--input", "/data/ad_data.csv", "--output", "/results"]
