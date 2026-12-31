FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254
WORKDIR /engine
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
ENV PYTHONPATH=/engine/src OPENBLAS_NUM_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2 PYTHONDONTWRITEBYTECODE=1
COPY src src
COPY tests tests
ENTRYPOINT ["python","-m","lynxify_engine"]
