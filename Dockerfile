FROM python:3.12-slim-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends bash ca-certificates curl git jq tini unzip util-linux \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agent.py supervise.py ./
COPY kit ./kit
# "task" runs the commands of P2 tasks. The code and the data folder are closed to it.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin task \
 && mkdir -p /data /work && chmod 700 /app /data && chmod 711 /work
ENV PYTHONUNBUFFERED=1 TZ=IST-5:30
# tini clears away finished background processes that a task command left behind
ENTRYPOINT ["tini", "--"]
CMD ["python", "/app/supervise.py"]
