# trading-algo

Research system for one question: is there a real, robust edge in a simple trend strategy on
EURUSD, GBPUSD, USDJPY, AUDUSD and XAUUSD, after realistic costs? It is built in phases, research
first. Nothing trades live. See `CLAUDE.md` for the rules and `docs/` for each phase.

- Python 3.11, `pip install -e python`, tests: `python -m pytest python/tests`
- Config: `config/*.yaml` (no parameters in code)
- Data: `data/` (downloaded and derived; **not in git**)

## Data licensing (read before making this repository public)

Some inputs may be used for personal research only and must never be committed or
redistributed. They live under `data/`, which `.gitignore` excludes:

- **Historical news calendar.** `data/news/raw/ff_hf/` is a scrape of ForexFactory's calendar
  from Hugging Face (`Tropstan/Forex_Factory_Calendar`). Its README limits use to "educational and
  research purposes" and asks users to respect ForexFactory's terms. Every file derived from it,
  such as `data/news/calendar.parquet`, falls under the same terms. The live feed cache
  (`data/news/live/`) is ForexFactory content too.
- **Price data.** HistData M1 files and broker (MT5) bars, ticks and specs are covered by their
  providers' terms.

Official central-bank and statistics-office dates (Fed, BoJ and the others) are public, but they
are stored next to the derived files under `data/` all the same. Before publishing, check that
`git ls-files data` is empty.
