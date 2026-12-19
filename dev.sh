#!/usr/bin/env bash
trap 'kill 0' EXIT
./tailwindcss -i ./static/src/input.css -o ./static/css/output.css --watch &
fastapi dev main.py --host 0.0.0.0