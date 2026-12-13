#!/usr/bin/env bash
# Build step for Render (run from the backend folder).
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt
python manage.py collectstatic --noinput

# Headless Chromium for the automatic LSK register check.
# PLAYWRIGHT_BROWSERS_PATH keeps it inside the project so it is still there at runtime.
if [ "${LSK_AUTO_CHECK:-1}" != "0" ]; then
  python -m playwright install chromium || echo "Chromium install failed: LSK checks will wait for an admin."
fi
