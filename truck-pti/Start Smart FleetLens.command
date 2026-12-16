#!/bin/zsh
# FleetLens with the local AI inspector (Qwen2.5-VL 3B via Ollama, ~3.5 GB RAM).
cd "$(dirname "$0")" || exit 1
PORT=11435
export OLLAMA_HOST=127.0.0.1:$PORT OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_KEEP_ALIVE=2m
if ! /usr/bin/curl -fsS --max-time 2 --noproxy '*' http://127.0.0.1:$PORT/api/tags >/dev/null 2>&1; then
  ollama serve > /tmp/fleetlens-ollama.log 2>&1 &
  OLLAMA_PID=$!
  trap 'kill $OLLAMA_PID 2>/dev/null' EXIT
  for i in {1..30}; do /usr/bin/curl -fsS --noproxy '*' http://127.0.0.1:$PORT/api/tags >/dev/null 2>&1 && break; sleep 0.5; done
fi
ollama list | grep -q 'qwen2.5vl:3b' || ollama pull qwen2.5vl:3b
PY=.venv/bin/python; [ -x $PY ] || PY=python3
(sleep 3; /usr/bin/open http://127.0.0.1:5065/driver) &
echo 'FleetLens: driver http://127.0.0.1:5065/driver   fleet http://127.0.0.1:5065/review'
$PY run.py --scratch-v2 --vision-port $PORT
