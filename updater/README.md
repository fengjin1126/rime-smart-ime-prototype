# Smart IME Updater

The updater runs outside Rime. Rime only reads local TSV files from
`domains/*.tsv`; network access and AI extraction happen here.

## DeepSeek extraction

Set your API key:

```bash
export DEEPSEEK_API_KEY="..."
```

Run a dry-run update:

```bash
cd /Users/fengjin/workspace/rime-smart-ime-prototype
SMART_IME_AI_COMMAND="python3 scripts/deepseek_extract_terms.py" \
python3 scripts/update_domains.py --dry-run
```

Write project TSV files:

```bash
SMART_IME_AI_COMMAND="python3 scripts/deepseek_extract_terms.py" \
python3 scripts/update_domains.py
```

Then copy the generated TSV files into Rime when you want to test them:

```bash
cp domains/*.tsv ~/Library/Rime/domains/
```

## Design

- `domain_sources.json` defines domains and source text files.
- `sources/*.txt` are local source snapshots for now.
- `scripts/deepseek_extract_terms.py` turns source text into JSON terms.
- `scripts/update_domains.py` validates, merges, deduplicates, and writes TSV.

Do not send user input history to the extractor. Only public source text should
go to the API.

## Source discovery

Let DeepSeek plan search queries and save web-result snapshots. `bing-rss` is
the no-key prototype provider:

```bash
python3 scripts/discover_sources.py --provider bing-rss
```

Preview without writing files:

```bash
python3 scripts/discover_sources.py --provider bing-rss --dry-run
```

If you later add a Brave Search API key, the same script can use Brave:

```bash
export BRAVE_SEARCH_API_KEY="..."
python3 scripts/discover_sources.py --provider brave
```

Tavily is also supported and is the first provider used by `--provider auto`
when `TAVILY_API_KEY` is set:

```bash
export TAVILY_API_KEY="..."
python3 scripts/discover_sources.py --provider tavily
```

Provider order for `--provider auto`:

```text
Tavily -> Brave -> Bing RSS
```

The generated files are `updater/sources/*.web.txt`. They are included by
`domain_sources.json`, so the next `update_domains.py` run can feed them to the
extractor.

Each domain can define a `search_strategy` in `domain_sources.json`:

- `search_hint`: prompt guidance for DeepSeek query planning.
- `seed_queries`: fallback or anchor queries.
- `preferred_sites`: sources to prioritize and expand with `site:`.
- `blocked_sites`: sources to filter out after search.
