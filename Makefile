.PHONY: test demo services services-stop video

test:
	python -m pytest -q

demo:
	python -m shramii demo
	python scripts/build_demo.py

services:
	docker compose -p shramii-assignment up -d --wait

services-stop:
	docker compose -p shramii-assignment stop

video:
	python scripts/build_video.py
