.PHONY: venv install run-extract run-validate run-api full-run docker-build clean

VENV ?= .venv
PYTHON = $(VENV)/bin/python
PIP = $(VENV)/bin/pip

venv:
	python3 -m venv $(VENV)

install: venv
	$(PIP) install -r requirements.txt

run-extract:
	$(PYTHON) -m invoice_qc.cli extract --pdf-dir sample_pdfs --output extracted.json

run-validate:
	$(PYTHON) -m invoice_qc.cli validate --input extracted.json --report report.json

run-api:
	uvicorn invoice_qc.api:app --reload --port 8000

full-run: run-extract run-validate

docker-build:
	docker build -t invoice-qc-service:latest .

clean:
	rm -f extracted.json report.json
