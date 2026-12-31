PYTHON ?= python3
export MPLBACKEND = Agg
export OPENBLAS_NUM_THREADS = 1
export VECLIB_MAXIMUM_THREADS = 1
export MPLCONFIGDIR = .mplcache

.PHONY: data acquire freeze analysis figures test reproduce
data:
	$(PYTHON) -m src.analysis.check_data

acquire:
	$(PYTHON) -m src.collection.archive
	$(PYTHON) -m src.collection.history
	$(PYTHON) -m src.collection.fetch --profiles-only
	$(PYTHON) -m src.processing.assemble
	$(PYTHON) -m src.collection.finish_histories
	$(PYTHON) -m src.processing.assemble

freeze:
	$(PYTHON) -m src.analysis.freeze
	$(PYTHON) -m src.analysis.check_data --write

analysis: data
	$(PYTHON) -m src.analysis.experiment
	$(PYTHON) -m src.analysis.placement_sensitivity

figures: analysis
	$(PYTHON) -m src.analysis.figures
	$(PYTHON) -m src.analysis.manuscript_tables

test:
	$(PYTHON) -m unittest discover -s tests -v

reproduce: figures
	$(MAKE) test PYTHON=$(PYTHON)
