.PHONY: install lint test coverage generate run whatif all

install:
	python -m pip install -r requirements.txt

lint:
	python -m ruff check .

test:
	python -m pytest -q

coverage:
	python -m pytest --cov=lead_engine --cov-report=term-missing --cov-fail-under=95

generate:
	python -m lead_engine generate

run:
	python -m lead_engine run

whatif:
	python -m lead_engine whatif

all: lint coverage run whatif
