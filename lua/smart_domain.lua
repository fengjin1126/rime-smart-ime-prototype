local data = require("smart_domain_data")

local active_threshold = 3

local function domain_score(context, domain)
  return tonumber(context:get_property("smart_domain_score_" .. domain) or "0") or 0
end

local function should_yield(entry, context)
  if entry.trigger then
    return true
  end
  return domain_score(context, entry.domain) >= active_threshold
end

local function entry_comment(entry, context)
  local score = domain_score(context, entry.domain)
  return string.format("[%s] %s/%d", entry.label, entry.category, score)
end

local function translator(input, seg, env)
  local code = data.normalize(input)
  if #code < 2 then
    return
  end

  local lexicon = data.load()
  local context = env.engine.context
  for _, entry in ipairs(lexicon.entries) do
    if entry.code == code and should_yield(entry, context) then
      local cand = Candidate("smart_domain", seg.start, seg._end, entry.text, entry_comment(entry, context))
      cand.quality = 100
      yield(cand)
    end
  end
end

local function comment_filter(input, env)
  local lexicon = data.load()
  local context = env.engine.context

  for cand in input:iter() do
    for _, entry in ipairs(lexicon.entries) do
      if cand.text == entry.text and should_yield(entry, context) then
        cand:get_genuine().comment = entry_comment(entry, context)
        break
      end
    end
    yield(cand)
  end
end

return {
  translator = translator,
  comment_filter = comment_filter,
}
