.PHONY: setup validate film test clean

setup:
	uv sync

validate:
	uv run python -m pipeline.run validate

film:
	uv run python -m pipeline.run all

test:
	uv run pytest -q

clean:
	rm -rf outputs/keyframes/* outputs/shots/* outputs/narration/* outputs/music/* outputs/final/*
	rm -f runs.jsonl

serve:
	python -m http.server 8080