FROM rust:1.99.0-slim AS builder

WORKDIR /app

# The dependencies first, built with an empty program: while Cargo.toml and Cargo.lock do not change, this layer is reused.
COPY Cargo.toml Cargo.lock ./
RUN mkdir src && echo 'fn main() {}' > src/main.rs && touch src/lib.rs \
    && cargo build --release --locked \
    && rm -rf src

COPY src ./src
# Cargo compares the time of the files, and the empty program above is newer than the copied ones.
RUN touch src/main.rs src/lib.rs && cargo build --release --locked


FROM debian:trixie-slim

RUN useradd --system --uid 10001 --no-create-home app
COPY --from=builder /app/target/release/video_streaming /usr/local/bin/video_streaming
USER 10001

EXPOSE 8000

ENTRYPOINT ["video_streaming"]
