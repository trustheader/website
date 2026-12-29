cloud-bootstrap:
    uv python install --no-bin 3.15
    uv sync --locked --managed-python
    if ! fnm exec --using=26 -- node --version >/dev/null 2>&1; then fnm install 26; fi
    just cloud-node npm ci --no-audit --no-fund

[positional-arguments]
cloud-node command *args:
    WRANGLER_SEND_METRICS=false fnm exec --using=26 -- "$@"

cloud-build: build

cloud-check:
    just cloud-node just check

build:
    uv run --locked python build.py
    test -s site/index.html

# Build the site directly with python3 (stdlib only, no virtualenv).
build-deploy:
    python3 build.py
    test -s site/index.html

render-images:
    bash scripts/render-images.sh

fmt:
    uv run --locked ruff format

fmt-check:
    uv run --locked ruff format --check

lint:
    uv run --locked ruff check

typecheck:
    uv run --locked ty check

# Parse as browser scripts, without running them or using package.json's module mode.
check-js:
    find static/js -type f -name '*.js' -exec node -e '\
        const { readFileSync } = require("node:fs"); \
        const { Script } = require("node:vm"); \
        for (const filename of process.argv.slice(1)) { \
            new Script(readFileSync(filename, "utf8"), { filename }); \
        }' -- {} +

test: build
    uv run --locked python -m unittest discover -s tests

# Read the dry-run output: Wrangler can warn about unknown keys and still exit 0.
worker-check:
    npm run build

check: check-js fmt-check lint typecheck test worker-check
