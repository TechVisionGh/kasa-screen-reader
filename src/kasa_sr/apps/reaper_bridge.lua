-- Kasa REAPER Bridge: independent ReaScript, run from the Actions list.
-- Only explicitly requested read-only queries and track bookmark selection.
local r = reaper
local root = (os.getenv("APPDATA") or "") .. "\\KasaScreenReader\\reaper-bridge"
r.RecursiveCreateDirectory(root, 0)
local section = "KasaREAPERBridge"
-- A second launch stops the previous companion, rather than creating two listeners.
local token = tostring(r.time_precise())
if r.GetExtState(section, "running") ~= "" then
  r.DeleteExtState(section, "running", false)
  return
end
r.SetExtState(section, "running", token, false)
r.atexit(function()
  if r.GetExtState(section, "running") == token then
    r.DeleteExtState(section, "running", false)
  end
end)

local function track_name(tr)
  if not tr then return "No track selected." end
  local _, name = r.GetTrackName(tr)
  return name ~= "" and name or "Unnamed track"
end
local function selected(p)
  return r.GetSelectedTrack2(p, 0, true)
end
local function position(p, t)
  return r.format_timestr_pos(t, "", 0)
end
local function project_name(p)
  local name = r.GetProjectName(p)
  return name ~= "" and name or "Untitled project"
end
local function track_by_guid(p, guid)
  if not guid or guid == "" then return nil end
  local master = r.GetMasterTrack(p)
  if r.GetTrackGUID(master) == guid then return master end
  for i = 0, r.CountTracks(p)-1 do
    local tr = r.GetTrack(p, i)
    if r.GetTrackGUID(tr) == guid then return tr end
  end
end
local function bookmark(p, slot)
  local _, guid = r.GetProjExtState(p, section, "track" .. slot)
  return track_by_guid(p, guid)
end

local function execute(command)
  local p = r.EnumProjects(-1, "")
  if not p then return "No REAPER project is open." end
  local tr = selected(p)
  if command == "status" then
    local state = r.GetPlayStateEx(p)
    local transport = (state & 4) ~= 0 and "Recording" or
                      (state & 2) ~= 0 and "Paused" or
                      (state & 1) ~= 0 and "Playing" or "Stopped"
    local pos = (state & 1) ~= 0 and r.GetPlayPositionEx(p) or r.GetCursorPositionEx(p)
    return project_name(p) .. ". " .. transport .. ". Position " .. position(p, pos)
      .. ". " .. r.CountTracks(p) .. " tracks. Selected: " .. track_name(tr)
      .. (tr and (". " .. (r.GetMediaTrackInfo_Value(tr, "B_MUTE") > 0 and "Muted" or "Unmuted")
      .. (r.GetMediaTrackInfo_Value(tr, "I_SOLO") > 0 and ", soloed" or "")
      .. (r.GetMediaTrackInfo_Value(tr, "I_RECARM") > 0 and ", record armed" or "")) or "")
  elseif command == "last" then
    if r.GetTouchedOrFocusedFX then
      local ok, ti, ii, _, fx, param = r.GetTouchedOrFocusedFX(0)
      if ok and ii == -1 and param >= 0 then
        local touched = ti == -1 and r.GetMasterTrack(p) or r.GetTrack(p, ti)
        if touched then
          local _, fn = r.TrackFX_GetFXName(touched, fx, "")
          local _, pn = r.TrackFX_GetParamName(touched, fx, param, "")
          local _, pv = r.TrackFX_GetFormattedParamValue(touched, fx, param, "")
          return track_name(touched) .. ", " .. fn .. ", " .. pn .. ", " .. pv
        end
      end
    end
    local last = r.GetLastTouchedTrack()
    return last and r.ValidatePtr2(p, last, "MediaTrack*") and track_name(last) or track_name(tr)
  elseif command == "bookmarks" then
    local lines = {}
    for _, slot in ipairs({1,2,3,4,5,6,7,8,9,0}) do
      local saved = bookmark(p, slot)
      if saved then lines[#lines+1] = "Bookmark " .. slot .. ": " .. track_name(saved) end
    end
    return #lines > 0 and table.concat(lines, "\n") or "No track bookmarks in this project."
  elseif command:match("^save:%d$") then
    if not tr then return "Select a track before saving a bookmark." end
    local slot = command:sub(-1)
    -- Track GUIDs survive renaming and reordering, and stay with the saved project.
    r.SetProjExtState(p, section, "track" .. slot, r.GetTrackGUID(tr))
    return "Bookmark " .. slot .. " saved: " .. track_name(tr)
  elseif command:match("^goto:%d$") then
    local slot = command:sub(-1)
    local saved = bookmark(p, slot)
    if not saved then return "Bookmark " .. slot .. " is empty or the track was removed." end
    r.SetOnlyTrackSelected(saved)
    r.Main_OnCommand(40913, 0) -- scroll selected tracks into view
    return "Bookmark " .. slot .. ": " .. track_name(saved)
  elseif command == "tracks" then
    local lines = {}
    local count = r.CountTracks(p)
    for i = 0, math.min(count, 250)-1 do
      local track = r.GetTrack(p, i)
      local words = "Track " .. (i + 1) .. ": " .. track_name(track)
      if r.GetMediaTrackInfo_Value(track, "I_SELECTED") > 0 then words = words .. ", selected" end
      if r.GetMediaTrackInfo_Value(track, "B_MUTE") > 0 then words = words .. ", muted" end
      if r.GetMediaTrackInfo_Value(track, "I_SOLO") > 0 then words = words .. ", soloed" end
      if r.GetMediaTrackInfo_Value(track, "I_RECARM") > 0 then words = words .. ", record armed" end
      lines[#lines+1] = words
    end
    if count > 250 then lines[#lines+1] = "First 250 of " .. count .. " tracks." end
    return #lines > 0 and table.concat(lines, "\n") or "No tracks in this project."
  elseif command == "undo_status" then
    local undo = r.Undo_CanUndo2(p)
    local redo = r.Undo_CanRedo2(p)
    return "Undo: " .. (undo and undo ~= "" and undo or "nothing available")
      .. ". Redo: " .. (redo and redo ~= "" and redo or "nothing available")
  elseif command == "fx" then
    if not tr then return "Select a track first." end
    local lines, total = {track_name(tr)}, 0
    for fx = 0, r.TrackFX_GetCount(tr)-1 do
      local _, name = r.TrackFX_GetFXName(tr, fx, "")
      lines[#lines+1] = name
      for i = 0, r.TrackFX_GetNumParams(tr, fx)-1 do
        if total >= 100 then
          lines[#lines+1] = "First 100 parameters; remaining parameters not displayed."
          return table.concat(lines, "\n")
        end
        local _, pn = r.TrackFX_GetParamName(tr, fx, i, "")
        local _, pv = r.TrackFX_GetFormattedParamValue(tr, fx, i, "")
        lines[#lines+1] = pn .. ": " .. pv
        total = total + 1
      end
    end
    return #lines > 1 and table.concat(lines, "\n") or "No effects on " .. track_name(tr)
  elseif command == "compressor" then
    if not tr then return "Select a track first." end
    local lines = {}
    for fx = 0, r.TrackFX_GetCount(tr)-1 do
      local ok, value = r.TrackFX_GetNamedConfigParm(tr, fx, "GainReduction_dB")
      local db = ok and tonumber(value)
      if db then
        local _, name = r.TrackFX_GetFXName(tr, fx, "")
        lines[#lines+1] = track_name(tr) .. ", effect " .. (fx + 1) .. " " .. name .. ": " .. string.format("%.1f", db) .. " decibels gain reduction"
      end
    end
    return #lines > 0 and table.concat(lines, "\n") or "Gain reduction is not exposed by effects on this track."
  end
  return "Unsupported REAPER command."
end

local last_poll = 0
local function loop()
  if r.GetExtState(section, "running") ~= token then return end
  if r.time_precise() - last_poll > 0.04 then
    last_poll = r.time_precise()
    local f = io.open(root .. "\\request", "r")
    if f then
      local id, cmd, expires = f:read("*l", "*l", "*l")
      f:close()
      os.remove(root .. "\\request")
      if id and #id == 32 and id:match("^[0-9a-f]+$") and cmd and tonumber(expires)
          and os.time() <= tonumber(expires) then
        local ok, words = pcall(execute, cmd)
        if not ok then words = "The REAPER command could not be completed." end
        local out = root .. "\\reply-" .. id
        local reply = io.open(out .. ".tmp", "wb")
        if reply then
          reply:write(words:sub(1, 65536)); reply:close(); os.rename(out .. ".tmp", out)
        end
      end
    end
  end
  r.defer(loop)
end
loop()
