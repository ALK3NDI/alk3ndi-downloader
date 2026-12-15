
FROM python:3.12-slim

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    ca-certificates \
    curl \
    unzip \
    git \
    && rm -rf /var/lib/apt/lists/*

# Install Deno
RUN curl -fsSL https://deno.land/install.sh | sh

ENV DENO_INSTALL="/root/.deno"
ENV PATH="/root/.deno/bin:${PATH}"

# Install PO Token Provider server
RUN git clone --single-branch --depth 1 --branch 2.0.2 \
    https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git \
    /opt/bgutil-ytdlp-pot-provider

RUN cd /opt/bgutil-ytdlp-pot-provider/server \
    && deno install --allow-scripts=npm:canvas --frozen

# Python application
WORKDIR /app

COPY requirements.txt .
# Install all runtime dependencies, including yt-dlp, in one resolved step.
RUN pip install --no-cache-dir --upgrade -r requirements.txt \
    && python -c "import yt_dlp; print('yt-dlp runtime installed:', yt_dlp.version.__version__)"

COPY main.py .

ENV PORT=8000

# Start PO Token server locally, then FastAPI
CMD ["sh", "-c", "(cd /opt/bgutil-ytdlp-pot-provider/server/node_modules && deno run --allow-env --allow-net --allow-ffi=. --allow-read=. ../src/main.ts --port 4416) & exec uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
