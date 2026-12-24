FROM python:3.12-slim

# Tkinter / CustomTkinter system libraries
RUN apt-get update && apt-get install -y --no-install-recommends \
    tk \
    tcl \
    libx11-6 \
    && rm -rf /var/lib/apt/lists/*

# Dedicated non-root user for persistent key/DB files
RUN useradd --create-home --uid 10001 commnode

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=commnode:commnode . .

ENV COMMNODE_DATA_DIR=/app/data
RUN mkdir -p /app/data && chown commnode:commnode /app/data

USER commnode

CMD ["python", "main.py"]
