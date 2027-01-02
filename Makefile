PY = console/tests artexpit management tools tests release .github/gates.py
.PHONY: shell-check radon-check complexity-check length-check black-check isort-check check tests lint format types secrets hygiene complexity audit duplication
check: console-check tests secrets lint format types hygiene complexity audit duplication shell-check

shell-check:
	shellcheck release/*.sh
	shfmt -i 4 -sr -d release/*.sh

tests:
	python3 -B .github/gates.py test
secrets:
	gitleaks git --pre-commit --staged --redact .
lint:
	ruff check --extend-select I $(PY)
format: black-check isort-check
black-check:
	black --check $(PY)
isort-check:
	isort --profile black --check-only $(PY)
types:
	mypy --explicit-package-bases $(PY)
hygiene:
	python3 .github/hygiene.py
	vulture $(PY) --min-confidence 90
complexity: radon-check complexity-check length-check
radon-check:
	@report="$$(radon cc -s -n C $(PY))" || exit 1; \
	if [ -n "$$report" ]; then printf '%s\n' "$$report"; exit 1; fi
complexity-check:
	ruff check --select C901,PLR0913,PLR0915 $(PY)
length-check:
	awk 'FNR > 1000 {print FILENAME; err=1; nextfile} END {exit err}' console/tests/*.py artexpit/*.py management/*.py tools/*.py tests/*.py release/*.py .github/gates.py
audit:
	python3 -B .github/gates.py locks
	pip-audit --strict --disable-pip --require-hashes -r requirements.txt -r .github/requirements.txt
duplication:
	npx --yes --ignore-scripts jscpd@5.4.1 --format python --min-tokens 50 --threshold 5 artexpit management tests tools release

.PHONY: console-check
CHROME ?= $(shell command -v google-chrome || command -v chromium || printf '%s' '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
console-check:
	cd console && node tests/locks.mjs && npm ci --ignore-scripts --no-fund
	cd console && npm run check && npm run test:browser -- "$(CHROME)"
	cd console && mkdir -p dist && npm sbom --sbom-format cyclonedx > dist/console.cdx.json
	npx --yes --ignore-scripts jscpd@5.4.1 --format typescript,tsx,javascript,css --min-tokens 50 --threshold 5 console/src console/tests
