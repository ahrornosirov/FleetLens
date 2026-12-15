#!/bin/zsh
cd "$(dirname "$0")" || exit 1
url=http://127.0.0.1:5062
demo_ready() {
  /usr/bin/curl -fsS --max-time 2 --noproxy '*' "$url/api/config" 2>/dev/null | /usr/bin/grep -Eq '"showcase" *: *true'
}
if demo_ready; then
  /usr/bin/open "$url/"
  exit 0
fi
(
  for attempt in {1..50}; do
    if demo_ready; then
      /usr/bin/open "$url/"
      exit 0
    fi
    sleep 0.3
  done
  echo 'Check the terminal for a startup error.'
) &
echo 'Keep this window open during the demo. Press Control-C to stop and discard the demo edits.'
exec .venv/bin/python presentation.py
