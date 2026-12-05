# Usa un'immagine ufficiale di Python leggera
FROM python:3.11-slim

# Installa le dipendenze di sistema necessarie per il supporto grafico di Tkinter
RUN apt-get update && apt-get install -y \
    tk \
    tcl \
    && rm -rf /var/lib/apt/lists/*

# Imposta la cartella di lavoro all'interno del container
WORKDIR /app

# Copia il file delle dipendenze nella cartella di lavoro
COPY requirements.txt .

# Installa le dipendenze Python elencate nel file
RUN pip install --no-cache-dir -r requirements.txt

# Copia l'intero codice sorgente del progetto e le relative cartelle
COPY . .

# Specifica il comando di avvio dell'applicazione
CMD ["python", "main.py"]