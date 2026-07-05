# Rime Smart IME Prototype

This is an experimental Rime/Squirrel prototype for a smarter Chinese input
method. The core idea is to maintain local domain lexicons and activate them
dynamically from recent user input, instead of forcing the user to manually
switch dictionaries.

## Expected Result

When a user repeatedly types terms from a domain, the input method should infer
that the domain is currently relevant and raise related terms in candidate
results.

Example:

```text
User commits: 姬小满
Domain score: wangzhe +3
Later input: poxiao
Candidate: 破晓 [王者] item/3
```

The target behavior is multi-domain rather than single-mode switching:

```text
wangzhe: active score 3
ai: active score 4
daily chat: unaffected
```

Rime itself stays local and offline. Network access and AI extraction happen in
an external updater that writes local TSV lexicons.

## Current Prototype

- `lua/`: Rime Lua logic for candidates, domain comments, and domain scoring.
- `domains/*.tsv`: local domain lexicons read by the Rime Lua modules.
- `luna_pinyin_simp.custom.yaml`: patch for `朙月拼音·简化字`.
- `scripts/update_domains.py`: merges extracted terms into domain TSV files.
- `scripts/deepseek_extract_terms.py`: optional DeepSeek extractor.
- `scripts/discover_sources.py`: source discovery via search providers.
- `updater/domain_sources.json`: domain source and search strategy config.

Implemented:

- Multi-domain scores.
- Wangzhe and AI sample lexicons.
- Candidate injection for domain terms.
- Comment filter for terms that already exist in Rime's base dictionary.
- Offline updater pipeline.
- DeepSeek-based term extraction.
- Search discovery with strategy config and provider fallback.

## Local Rime Install

Copy the prototype files into your Rime user directory:

```bash
cp rime.lua ~/Library/Rime/
cp luna_pinyin_simp.custom.yaml ~/Library/Rime/
mkdir -p ~/Library/Rime/lua ~/Library/Rime/domains
cp lua/*.lua ~/Library/Rime/lua/
cp domains/*.tsv ~/Library/Rime/domains/
```

Then redeploy Squirrel/Rime from the menu bar.

## Updater Flow

Preview source discovery:

```bash
python3 scripts/discover_sources.py --provider bing-rss --dry-run
```

Save discovered source snapshots:

```bash
python3 scripts/discover_sources.py --provider bing-rss
```

Extract and merge terms with DeepSeek:

```bash
export DEEPSEEK_API_KEY="..."
SMART_IME_AI_COMMAND="python3 scripts/deepseek_extract_terms.py" \
python3 scripts/update_domains.py --dry-run
```

Write project TSV files:

```bash
SMART_IME_AI_COMMAND="python3 scripts/deepseek_extract_terms.py" \
python3 scripts/update_domains.py
```

## Roadmap

1. Improve source discovery quality with a real search API such as Tavily or
   Brave Search.
2. Fetch and clean full page content from selected high-quality sources.
3. Add stronger validation for extracted terms, pinyin, category, and weight.
4. Add user-visible debug tooling for domain scores.
5. Add a safe sync command from project `domains/*.tsv` to `~/Library/Rime`.
6. Explore online new-word learning inspired by OpenIME mismatch n-grams.

## Privacy

Do not send user input history to external APIs. The updater should only send
public source text, selected domain names, and existing public lexicon terms.

Do not commit API keys.
