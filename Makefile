.PHONY: up down restart logs gpu health test
up:
	docker compose up -d --build
down:
	docker compose down
restart:
	docker compose restart
logs:
	docker compose logs -f --tail=100
gpu:
	watch -n 1 nvidia-smi
health:
	curl -fsS http://localhost:8000/health | python3 -m json.tool
test:
	docker run --rm -v "$(CURDIR):/app" -w /app python:3.12-slim sh -c 'pip install -q -r tests/requirements.txt && python -m pytest -q'
