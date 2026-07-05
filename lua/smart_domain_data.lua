local M = {}

local data_dir = (os.getenv("HOME") or "") .. "/Library/Rime/domains"
local domain_files = {
  data_dir .. "/wangzhe.tsv",
  data_dir .. "/ai.tsv",
}

local cache = nil

local function normalize(input)
  return string.lower((input or ""):gsub("[^A-Za-z]", ""))
end

local function split_tsv(line)
  local cols = {}
  for col in string.gmatch(line .. "\t", "([^\t]*)\t") do
    table.insert(cols, col)
  end
  return cols
end

local function add_entry(result, cols)
  local domain = cols[1]
  local label = cols[2]
  local text = cols[3]
  local code = normalize(cols[4])
  local category = cols[5]
  local weight = tonumber(cols[6]) or 1
  local trigger = cols[7] == "1"

  if domain == nil or domain == "" or text == nil or text == "" or code == "" then
    return
  end

  local entry = {
    domain = domain,
    label = label,
    text = text,
    code = code,
    category = category,
    weight = weight,
    trigger = trigger,
  }

  table.insert(result.entries, entry)
  if not result.domain_seen[domain] then
    result.domain_seen[domain] = true
    table.insert(result.domains, domain)
  end
  result.triggers[text] = result.triggers[text] or {}
  table.insert(result.triggers[text], entry)
end

function M.load()
  if cache ~= nil then
    return cache
  end

  local result = { entries = {}, triggers = {}, domains = {}, domain_seen = {} }
  for _, path in ipairs(domain_files) do
    local file = io.open(path, "r")
    if file ~= nil then
      for line in file:lines() do
        if line ~= "" and string.sub(line, 1, 1) ~= "#" then
          add_entry(result, split_tsv(line))
        end
      end
      file:close()
    end
  end

  cache = result
  return cache
end

function M.normalize(input)
  return normalize(input)
end

return M
