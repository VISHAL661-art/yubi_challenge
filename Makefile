.PHONY: run test local
run:
	docker build -t yubi-apms . && docker run --rm yubi-apms
test:
	python -m pytest
local:
	PYTHONPATH=src python -m apms.cli run --out out
