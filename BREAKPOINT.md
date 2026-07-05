# Breakpoint Notes

Date: 2026-07-05

## What Is Working

- Squirrel/Rime is installed and using `朙月拼音·简化字`.
- VSCode auto-ASCII behavior was disabled in local Rime config.
- Rime Lua prototype is working with:
  - domain term candidate generation,
  - multi-domain scoring,
  - comment annotations for existing Rime candidates,
  - Wangzhe and AI domain lexicons.
- Domain lexicons were moved out of Lua into TSV files:
  - `domains/wangzhe.tsv`
  - `domains/ai.tsv`
- Updater v0 exists:
  - `update_domains.py` merges extracted terms into TSV.
  - `deepseek_extract_terms.py` calls DeepSeek for structured term extraction.
  - `discover_sources.py` can discover source snippets through search.
- Search strategy is now configured per domain in `updater/domain_sources.json`.
- Providers supported by discovery:
  - `tavily` via `TAVILY_API_KEY`,
  - `brave` via `BRAVE_SEARCH_API_KEY`,
  - `bing-rss` as a no-key prototype fallback,
  - `auto` as Tavily -> Brave -> Bing RSS.

## What Is Not Done

- TSV updates are not automatically synced into `~/Library/Rime/domains`.
- Search quality is still rough with `bing-rss`; it is only a prototype fallback.
- Full page fetching and cleaning is not implemented yet.
- Extracted terms are not deeply validated beyond basic JSON/field cleanup.
- Domain score tuning is rough.
- No UI/debug panel exists for domain scores.
- No automated tests yet.
- The OpenIME-style new-word learning module is not implemented.

## Next Best Step

Implement source page fetching after discovery:

```text
search results
-> AI/source filter
-> fetch selected pages
-> clean readable text
-> feed full text to DeepSeek extractor
-> update domains/*.tsv
```

This should improve term extraction much more than relying on search snippets.

## Important Safety Notes

- Do not commit API keys.
- Prefer `DEEPSEEK_API_KEY`, `TAVILY_API_KEY`, and `BRAVE_SEARCH_API_KEY` as
  environment variables.
- Do not upload `~/Library/Rime` or user database files.
- Do not send user input history to DeepSeek or any search provider.
