.PHONY: install data report test

install:
	pip install -e ".[dev]"

data:          ## regenerate the synthetic branch files
	python scripts/generate_data.py --seed 42

report:        ## one command: clean, validate, load, report
	sme-report run

test:
	pytest
