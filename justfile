cloud-bootstrap:
    uv python install --no-bin 3.15
    uv venv --allow-existing --managed-python --python 3.15 .venv
    uv pip install --python .venv/bin/python .
    if ! fnm exec --using=26 -- node --version >/dev/null 2>&1; then fnm install 26; fi
    just cloud-node npm ci --no-audit --no-fund

[positional-arguments]
cloud-node command *args:
    WRANGLER_SEND_METRICS=false fnm exec --using=26 -- "$@"

cloud-build:
    .venv/bin/python build.py
    test -s site/index.html

cloud-check: cloud-build
    .venv/bin/python -m unittest discover -s tests
    just cloud-node npm run build
