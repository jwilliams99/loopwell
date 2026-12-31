PY = artexpit tools tests
.PHONY: check tests lint format types secrets hygiene complexity audit duplication
check: tests secrets lint format types hygiene complexity audit duplication

tests:
	python3 -B -m unittest discover -s tests -v
secrets:
	gitleaks git --pre-commit --staged --redact .
lint:
	ruff check --extend-select I $(PY)
format:
	black --check $(PY)
	isort --profile black --check-only $(PY)
types:
	mypy --explicit-package-bases $(PY)
hygiene:
	python3 .github/hygiene.py
	vulture $(PY) --min-confidence 90
complexity:
	radon cc -s -n C $(PY)
	ruff check --select C901,PLR0913,PLR0915 $(PY)
	awk 'FNR > 1000 {print FILENAME; err=1; nextfile} END {exit err}' artexpit/*.py tools/*.py tests/*.py
audit:
	pip-audit --strict -r .github/quality.txt
duplication:
	npx --yes --ignore-scripts jscpd@5.4.1 --format python --min-tokens 50 --threshold 5 artexpit tests tools
