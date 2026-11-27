# RBI circulars RAG chatbot in a container: start.py cleans the PDFs, builds the database
# and starts the Streamlit chat, in that order.
# Ollama (qwen3:8b + nomic-embed-text) is NOT inside the image: it runs on the PC
# (or in the "ollama" service of docker-compose.yml) and is reached through OLLAMA_HOST.
# The PDFs, the cleaned JSON and the vector database are NOT inside the image either:
# they are mounted as folders, so the image stays small and nothing is rebuilt.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/models/huggingface \
    OLLAMA_HOST=http://host.docker.internal:11434

WORKDIR /app

# CPU-only torch first (about 200 MB instead of more than 2 GB with CUDA), then the rest.
COPY requirements.txt .
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r requirements.txt

# Only the code and the test sets (see .dockerignore).
COPY . .

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=6h \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=4)"

# start.py: Ollama check -> clean_pdfs.py -> app.py -> Streamlit (eval.py stays manual)
CMD ["python", "start.py"]
