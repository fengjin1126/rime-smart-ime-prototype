local data = require("smart_domain_data")

local max_score = 12
local decay_per_commit = 1

local function clamp_score(score)
  if score < 0 then
    return 0
  end
  if score > max_score then
    return max_score
  end
  return score
end

local function score_commit(text, lexicon)
  local deltas = {}

  for trigger_text, entries in pairs(lexicon.triggers) do
    if string.find(text, trigger_text, 1, true) then
      for _, entry in ipairs(entries) do
        deltas[entry.domain] = (deltas[entry.domain] or 0) + entry.weight
      end
    end
  end

  return deltas
end

local function set_score_property(context, domain, score)
  context:set_property("smart_domain_score_" .. domain, tostring(score))
end

local processor = {}

function processor.init(env)
  env.lexicon = data.load()
  env.domain_scores = {}
  env.notifier = env.engine.context.commit_notifier:connect(function(ctx)
    local text = ctx:get_commit_text()
    local deltas = score_commit(text, env.lexicon)
    local touched = {}

    for domain, delta in pairs(deltas) do
      touched[domain] = true
      env.domain_scores[domain] = clamp_score((env.domain_scores[domain] or 0) + delta)
    end

    for _, domain in ipairs(env.lexicon.domains) do
      if not touched[domain] then
        env.domain_scores[domain] = clamp_score((env.domain_scores[domain] or 0) - decay_per_commit)
      end
      set_score_property(ctx, domain, env.domain_scores[domain] or 0)
    end
  end)
end

function processor.fini(env)
  if env.notifier then
    env.notifier:disconnect()
  end
end

function processor.func(key, env)
  return 2
end

return processor
