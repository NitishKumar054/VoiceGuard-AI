.PHONY: run test benchmark docker-run

run:
	cd src/frontend && npm ci && npm run build
	python -m uvicorn src.main:app --host 0.0.0.0 --port 8000

test:
	pytest -v

benchmark:
	python benchmarks/benchmark.py --count 100000

docker-run:
	docker build -t voiceguard-ai . && docker run --rm -p 8000:8000 voiceguard-ai
