# alchemist-middleware — dev tasks.
# The AWS peer is stubbed by a local SE-1 echo server until backend CP exists (PROMPT step 3).

CONTRACTS_PATH ?= ../1145-contract

.PHONY: deps deps-pinned dev run echo test lint fmt proto docker

# Editable-install the contracts package locally so SE-1/domain shapes import for real.
# Dev-only override for local hacking against a sibling ../1145-contract checkout.
deps:
	pip install -e $(CONTRACTS_PATH)
	pip install -e ".[dev]"

# CI/prod: resolve alchemist-contracts==0.1.0 from CodeArtifact (the pinned seam),
# not the local editable path. This is the version drift protection turns on.
deps-pinned:
	pip install -e ".[dev]"      # pulls alchemist-contracts==0.1.0 from CodeArtifact

run:
	uvicorn alchemist_middleware.app:app --host 0.0.0.0 --port 8080 --reload

# Local AWS peer stub: a gRPC server implementing Se1Bridge that echoes utterances back as reply-text.
echo:
	python -m alchemist_middleware.seam.session_bridge.echo_stub

test:
	pytest -q

lint:
	ruff check src tests

fmt:
	ruff format src tests

docker:
	docker build -t alchemist-middleware:dev .

# Bring up the edge + the echo stub together.
dev:
	docker compose up --build
