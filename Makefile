.PHONY: install run test seed
install:
	python -m pip install -e ".[dev]"
run:
	python -m uvicorn app.main:app --reload
test:
	python -m pytest -q
seed:
	python -m app.seed

