.PHONY: up up-gpu down restart logs gpu health test

up:
	docker compose up -d --build

up-gpu:
	docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build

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
	docker run --rm --user 0 -v "$(CURDIR):/app:ro" -w /app vantage-api sh -c 'pip install -q -r tests/requirements.txt && python -m pytest -q -p no:cacheprovider'
