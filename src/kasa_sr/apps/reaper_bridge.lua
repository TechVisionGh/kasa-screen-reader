-- Kasa REAPER Bridge: independent ReaScript, run from the Actions list.
-- Explicit queries, track bookmarks and guarded, undoable mixer and effect adjustments.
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

-- A mixer reading arms exactly one adjustment on the same selected track.
-- Do not retain permissions across a project change, automation, playback or a stale reading.
local mix, cursor, param_edit
local function finite(v)
  return type(v) == "number" and v == v and math.abs(v) < math.huge
end
local function mixer_words(tr)
  local vol = r.GetMediaTrackInfo_Value(tr, "D_VOL")
  local pan = r.GetMediaTrackInfo_Value(tr, "D_PAN")
  local db = vol > 0 and string.format("%.1f decibels", 20 * math.log(vol, 10)) or "minus infinity decibels"
  local mode = r.GetMediaTrackInfo_Value(tr, "I_PANMODE")
  local stereo = mode == 6 and "dual pan mode; use native mixer for individual channels" or
      math.abs(pan) < 0.005 and "center" or
      string.format("%.0f percent %s", math.abs(pan) * 100, pan < 0 and "left" or "right")
  return track_name(tr) .. ". Volume " .. db .. ". Pan " .. stereo
    .. (r.GetMediaTrackInfo_Value(tr, "B_MUTE") > 0 and ". Muted" or ". Unmuted")
    .. (r.GetMediaTrackInfo_Value(tr, "I_SOLO") > 0 and ". Soloed" or "")
    .. (r.GetMediaTrackInfo_Value(tr, "I_RECARM") > 0 and ". Record armed" or "")
end
local function mixer_editable(p, tr)
  -- Only trim/read, no active transport, single selection, and no track envelopes.
  return r.GetPlayStateEx(p) == 0 and r.CountSelectedTracks2(p, true) == 1
    and r.GetMediaTrackInfo_Value(tr, "I_AUTOMODE") == 0
    and r.GetGlobalAutomationOverride() <= 0 and r.CountTrackEnvelopes(tr) == 0
end
local function mixer_command(p, tr, command)
  if command == "mixer" then
    mix = nil
    if not tr then return "Select a track first." end
    local words = mixer_words(tr)
    if mixer_editable(p, tr) then
      mix = {project=p, track=tr, guid=r.GetTrackGUID(tr), time=r.time_precise(),
             vol=r.GetMediaTrackInfo_Value(tr, "D_VOL"), pan=r.GetMediaTrackInfo_Value(tr, "D_PAN")}
      return words .. ". One adjustment available for 20 seconds."
    end
    return words .. ". Read only: stop playback, select one track, and use trim read with no track envelopes to adjust."
  end
  local saved = mix
  mix = nil  -- consume authorization even when the adjustment is refused
  if not tr or not saved or saved.project ~= p or saved.track ~= tr
    or saved.guid ~= r.GetTrackGUID(tr) or r.time_precise() - saved.time > 20
    or not mixer_editable(p, tr)
    or saved.vol ~= r.GetMediaTrackInfo_Value(tr, "D_VOL")
    or saved.pan ~= r.GetMediaTrackInfo_Value(tr, "D_PAN") then
    return "Mixer adjustment refused. Read the selected track mixer again with B in the REAPER layer."
  end
  local field, target
  if command == "volume_up" or command == "volume_down" then
    field = "D_VOL"
    if not finite(saved.vol) or saved.vol <= 0 then return "Volume is at silence or unavailable. Use the native mixer." end
    local db = 20 * math.log(saved.vol, 10)
    local nextdb = db + (command == "volume_up" and 1 or -1)
    if nextdb > 6 or nextdb < -150 then return "Volume adjustment exceeds the supported range. Use the native mixer." end
    target = 10 ^ (nextdb / 20)
  else
    field = "D_PAN"
    if not finite(saved.pan) or math.abs(saved.pan) > 1
      or (r.GetMediaTrackInfo_Value(tr, "I_PANMODE") ~= 0
          and r.GetMediaTrackInfo_Value(tr, "I_PANMODE") ~= 3) then
      return "This pan mode or value is not supported for adjustment."
    end
    target = math.max(-1, math.min(1, saved.pan + (command == "pan_right" and 0.05 or -0.05)))
    if target == saved.pan then return mixer_words(tr) .. ". Pan limit reached." end
  end
  r.Undo_BeginBlock2(p)
  local ok, changed = pcall(r.SetMediaTrackInfo_Value, tr, field, target)
  r.Undo_EndBlock2(p, "Kasa mixer adjustment", 1)
  if not ok or not changed then return "REAPER did not accept the mixer adjustment." end
  r.TrackList_AdjustWindows(false)
  r.UpdateArrange()
  return mixer_words(tr) .. ". Adjustment complete."
end
local function valid_cursor(p, tr, c)
  return c and tr and c.project == p and c.track == tr and c.guid == r.GetTrackGUID(tr)
    and c.fxguid and c.fxguid ~= "" and c.fx < r.TrackFX_GetCount(tr)
    and c.fxguid == r.TrackFX_GetFXGUID(tr, c.fx) and c.param < r.TrackFX_GetNumParams(tr, c.fx)
end
local function param_cursor(p, tr, command)
  if command == "param_first" then
    cursor = nil
    if not tr then return "Select a track first." end
    for fx = 0, r.TrackFX_GetCount(tr)-1 do
      if r.TrackFX_GetNumParams(tr, fx) > 0 then
        cursor = {project=p, track=tr, guid=r.GetTrackGUID(tr), fx=fx,
                  fxguid=r.TrackFX_GetFXGUID(tr, fx), param=0}
        break
      end
    end
    if not cursor then return "No exposed effect parameters on " .. track_name(tr) end
  end
  local c = cursor
  if not valid_cursor(p, tr, c) then
    cursor = nil
    return "Effect selection changed. Restart parameter review with F in the REAPER layer."
  end
  if command == "param_next" or command == "param_prev" then
    local direction = command == "param_next" and 1 or -1
    local fx, param = c.fx, c.param + direction
    while fx >= 0 and fx < r.TrackFX_GetCount(tr) do
      local count = r.TrackFX_GetNumParams(tr, fx)
      if param >= 0 and param < count then break end
      fx = fx + direction
      param = direction == 1 and 0 or (fx >= 0 and r.TrackFX_GetNumParams(tr, fx)-1 or -1)
    end
    if fx < 0 or fx >= r.TrackFX_GetCount(tr) then
      return direction == 1 and "Last exposed parameter." or "First exposed parameter."
    end
    c.fx, c.param, c.fxguid = fx, param, r.TrackFX_GetFXGUID(tr, fx)
  end
  local _, fxname = r.TrackFX_GetFXName(tr, c.fx, "")
  local ok, name = r.TrackFX_GetParamName(tr, c.fx, c.param, "")
  local formatted, value = r.TrackFX_GetFormattedParamValue(tr, c.fx, c.param, "")
  if not formatted or value == "" then
    local normalized = r.TrackFX_GetParamNormalized(tr, c.fx, c.param)
    value = finite(normalized) and string.format("%.1f percent of parameter range", normalized * 100)
      or "value unavailable"
  end
  return track_name(tr) .. ", effect " .. (c.fx + 1) .. ", " .. fxname .. ", parameter "
    .. (c.param + 1) .. " of " .. r.TrackFX_GetNumParams(tr, c.fx) .. ", "
    .. (ok and name ~= "" and name or "unnamed parameter") .. ", " .. value
end

-- Parameter writes require a stable provider identity, a known parameter type,
-- an unchanged stopped project, and a separate explicitly confirmed preview.
local function param_snapshot(p, tr)
  local c = cursor
  if not valid_cursor(p, tr, c) then return nil, "Restart parameter review with F." end
  if not mixer_editable(p, tr) then
    return nil, "Stop playback, select one track, and use trim read with no track envelopes."
  end
  if not (r.TrackFX_GetParamIdent and r.TrackFX_GetParamFromIdent and r.TrackFX_GetParameterStepSizes
      and r.TrackFX_GetEnabled and r.TrackFX_GetOffline and r.GetProjectStateChangeCount
      and r.GetFXEnvelope and r.TrackFX_SetParamNormalized) then
    return nil, "This REAPER version does not expose the required editing controls."
  end
  if r.TrackFX_GetOffline(tr, c.fx) ~= false or r.TrackFX_GetEnabled(tr, c.fx) ~= true then
    return nil, "The effect is offline or bypassed."
  end
  if r.GetFXEnvelope(tr, c.fx, c.param, false) then return nil, "This parameter has an automation envelope." end
  local ok, ident = r.TrackFX_GetParamIdent(tr, c.fx, c.param)
  if not ok or type(ident) ~= "string" or ident == "" or ident == ":bypass" or ident == ":wet"
    or ident == ":delta" or r.TrackFX_GetParamFromIdent(tr, c.fx, ident) ~= c.param then
    return nil, "The parameter does not have a supported stable identity."
  end
  local named, name = r.TrackFX_GetParamName(tr, c.fx, c.param, "")
  if not named or name == "" then return nil, "The parameter is unnamed." end
  local sizes, step, _, _, toggle = r.TrackFX_GetParameterStepSizes(tr, c.fx, c.param)
  if not sizes or (toggle ~= true and (toggle ~= false or step ~= 0)) then
    return nil, "This stepped or unknown parameter type is read only. Use the native effect interface."
  end
  local current = r.TrackFX_GetParamNormalized(tr, c.fx, c.param)
  if not finite(current) or current < 0 or current > 1 then return nil, "Parameter value unavailable." end
  return {project=p, track=tr, guid=c.guid, fx=c.fx, fxguid=c.fxguid, param=c.param,
    ident=ident, name=name, toggle=toggle, current=current, revision=r.GetProjectStateChangeCount(p)}
end
local function same_param(a, b)
  if not a or not b then return false end
  for _, field in ipairs({"project","track","guid","fx","fxguid","param","ident","name","toggle","current","revision"}) do
    if a[field] ~= b[field] then return false end
  end
  return true
end
local function preview_words(s, value)
  if r.TrackFX_FormatParamValueNormalized then
    local ok, formatted = r.TrackFX_FormatParamValueNormalized(s.track, s.fx, s.param, value, "")
    if ok and type(formatted) == "string" and formatted ~= "" then
      return formatted .. string.format(" (%.1f percent of parameter range)", value*100)
    end
  end
  return string.format("%.1f percent of parameter range", value*100)
end
local function param_edit_command(p, tr, command)
  if command == "param_cancel" then
    param_edit = nil
    return "Parameter edit canceled. No change applied."
  end
  local saved = param_edit
  param_edit = nil  -- failures and applies always consume the proposal
  if command == "param_prepare" then
    local s, reason = param_snapshot(p, tr)
    if not s then return "Parameter edit unavailable. " .. reason end
    s.target, s.time, s.previewed = s.current, r.time_precise(), false
    param_edit = s
    return param_cursor(p, tr, "param_read") .. ". Edit ready. Preview a value first; Shift Enter in the layer applies."
  end
  if not saved or r.time_precise() - saved.time > 30 then
    return "Parameter edit expired or not prepared. Press Shift P in the REAPER layer."
  end
  local s, reason = param_snapshot(p, tr)
  if not same_param(saved, s) then
    return "Parameter edit refused. Selection, project or value changed. " .. (reason or "Prepare the edit again.")
  end
  if command == "param_apply" then
    if not saved.previewed or saved.target == s.current then
      return "No changed value was previewed. No edit applied."
    end
    -- Explicit user confirmation only, one undo block, and read back actual value.
    r.Undo_BeginBlock2(p)
    local ok, accepted = pcall(r.TrackFX_SetParamNormalized, tr, s.fx, s.param, saved.target)
    r.Undo_EndBlock2(p, "Kasa effect parameter adjustment", -1)
    if not ok or not accepted then
      return "REAPER did not confirm the edit. " .. param_cursor(p, tr, "param_read") .. ". Check Undo if needed."
    end
    return "Applied. " .. param_cursor(p, tr, "param_read")
  end
  local up = command == "param_preview_up" or command == "param_fine_up"
  local fine = command == "param_fine_up" or command == "param_fine_down"
  local target
  if s.toggle then
    target = up and 1 or 0
  else
    local step = fine and 0.001 or 0.01
    target = math.max(0, math.min(1, saved.target + (up and step or -step)))
  end
  -- Don't round the original plug-in value: an up/down pair should net to zero.
  if math.abs(target - s.current) < 1e-12 then target = s.current end
  saved.target, saved.time, saved.previewed = target, r.time_precise(), true
  param_edit = saved
  return "Preview: " .. s.name .. ", " .. preview_words(s, target)
    .. ". Not applied. Shift Enter in the layer applies; Shift Escape cancels."
end
local EDIT_COMMANDS = {param_prepare=true, param_preview_up=true, param_preview_down=true,
    param_fine_up=true, param_fine_down=true, param_apply=true, param_cancel=true}

local function transport_state(state)
  if (state & 2) ~= 0 then
    return (state & 4) ~= 0 and "Recording paused" or "Paused"
  elseif (state & 4) ~= 0 then return "Recording"
  elseif (state & 1) ~= 0 then return "Playing"
  else return "Stopped" end
end
local function transport_words(p)
  return "Transport: " .. transport_state(r.GetPlayStateEx(p)) .. ". Repeat "
    .. (r.GetSetRepeatEx(p, -1) > 0 and "on." or "off.")
end
local function position_words(p)
  local state = r.GetPlayStateEx(p)
  local words = transport_words(p) .. " Edit cursor " .. position(p, r.GetCursorPositionEx(p))
  if (state & 7) ~= 0 then
    words = words .. ". Play position " .. position(p, r.GetPlayPositionEx(p))
  end
  return words
end
local function range_words(p, loop)
  local label = loop and "Loop points" or "Time selection"
  -- Explicit get-only call: never change the range or seek playback.
  local first, last = r.GetSet_LoopTimeRange2(p, false, loop, 0, 0, false)
  if not finite(first) or not finite(last) or last <= first then return label .. ": none." end
  return label .. ": start " .. position(p, first) .. ", end " .. position(p, last)
    .. string.format(", duration %.3f seconds.", last-first)
end
local function selected_items(p)
  local count = r.CountSelectedMediaItems(p)
  if count == 0 then return "No media items selected." end
  local lines = {count .. (count == 1 and " selected item." or " selected items.")}
  -- No mutation between enumeration calls; bound review size for large projects.
  for i = 0, math.min(count, 20)-1 do
    local item = r.GetSelectedMediaItem(p, i)
    if item then
      local take = r.GetActiveTake(item)
      local name = take and r.GetTakeName(take) or ""
      local first = r.GetMediaItemInfo_Value(item, "D_POSITION")
      local length = r.GetMediaItemInfo_Value(item, "D_LENGTH")
      local words = "Item " .. (i+1) .. ", " .. (name ~= "" and name or "Unnamed or empty item")
        .. ", track " .. track_name(r.GetMediaItem_Track(item))
      if finite(first) and finite(length) and length >= 0 then
        words = words .. ", start " .. position(p, first) .. ", end " .. position(p, first+length)
          .. string.format(", length %.3f seconds", length)
      end
      if r.GetMediaItemInfo_Value(item, "B_MUTE") > 0 then words = words .. ", muted" end
      if (r.GetMediaItemInfo_Value(item, "C_LOCK") & 1) ~= 0 then words = words .. ", locked" end
      if take then
        local rate = r.GetMediaItemTakeInfo_Value(take, "D_PLAYRATE")
        if finite(rate) then words = words .. string.format(", play rate %.2f", rate) end
      end
      lines[#lines+1] = words
    end
  end
  if count > 20 then lines[#lines+1] = "First 20 selected items shown." end
  return table.concat(lines, "\n")
end
local function armed_tracks(p)
  local lines, count = {}, 0
  for i = 0, r.CountTracks(p)-1 do
    local tr = r.GetTrack(p, i)
    if r.GetMediaTrackInfo_Value(tr, "I_RECARM") > 0 then
      count = count + 1
      if count <= 50 then
        lines[#lines+1] = "Track " .. (i+1) .. ", " .. track_name(tr)
          .. (r.GetMediaTrackInfo_Value(tr, "B_MUTE") > 0 and ", muted" or "")
      end
    end
  end
  if count == 0 then return "No record armed tracks." end
  table.insert(lines, 1, count .. (count == 1 and " record armed track." or " record armed tracks."))
  if count > 50 then lines[#lines+1] = "First 50 armed tracks shown." end
  return table.concat(lines, "\n")
end

-- Read the DAW's actual marker and region names; do not seek or change loop points.
local function marker_words(p)
  if not r.EnumProjectMarkers3 then return "Project markers are unavailable in this REAPER version." end
  local lines, cursor_pos = {}, r.GetCursorPositionEx(p)
  local seen = 0
  for i = 0, 99 do
    local ok, region, first, last, name, number = r.EnumProjectMarkers3(p, i)
    if not ok or ok <= 0 then break end
    seen = seen + 1
    if finite(first) and (not region or (finite(last) and last >= first)) then
      local label = region and "Region" or "Marker"
      name = type(name) == "string" and name:gsub("[%c]", " "):sub(1, 180) or ""
      local words = label .. " " .. tostring(number) .. ", " .. (name ~= "" and name or "Unnamed")
        .. ", start " .. position(p, first)
      if region then
        words = words .. ", end " .. position(p, last) .. string.format(", duration %.3f seconds", last-first)
        if finite(cursor_pos) and first <= cursor_pos and cursor_pos < last then words = words .. ", contains edit cursor" end
      end
      lines[#lines+1] = words
    end
  end
  if seen == 0 then return "No project markers or regions." end
  if #lines == 0 then return "Marker and region positions are unavailable." end
  table.insert(lines, 1, "Project markers and regions." .. (finite(cursor_pos) and " Edit cursor " .. position(p, cursor_pos) .. "." or ""))
  if seen == 100 and r.EnumProjectMarkers3(p,100) > 0 then lines[#lines+1] = "First 100 markers and regions shown." end
  return table.concat(lines, "\n")
end

local function tempo_at(p, t, label)
  if not finite(t) then return label .. ": position unavailable." end
  local numerator, denominator, bpm = r.TimeMap_GetTimeSigAtTime(p, t)
  if not finite(bpm) or bpm <= 0 or not finite(numerator) or numerator <= 0
      or not finite(denominator) or denominator <= 0 then return label .. ": tempo or time signature unavailable." end
  return label .. " " .. position(p, t) .. string.format(": %.2f BPM, %d over %d.", bpm, numerator, denominator)
end

local function tempo_words(p)
  if not r.TimeMap_GetTimeSigAtTime then return "Tempo information is unavailable in this REAPER version." end
  local words = tempo_at(p, r.GetCursorPositionEx(p), "Edit cursor")
  if (r.GetPlayStateEx(p) & 7) ~= 0 then
    words = words .. " " .. tempo_at(p, r.GetPlayPositionEx(p), "Play position")
  end
  return words
end

-- Track sends, receives and interface output names are read directly from REAPER.
-- In particular, a hardware output is not assumed to be a headphone or speaker.
local function routing_words(p, tr)
  if not tr or r.CountSelectedTracks2(p,true) ~= 1 then return "Select exactly one track or the master to review routing." end
  if not r.GetTrackNumSends or not r.GetTrackSendInfo_Value or not r.GetTrackSendName
      or not r.GetTrackReceiveName then return "Track routing is unavailable in this REAPER version." end
  local lines = {"Routing for " .. track_name(tr) .. "."}
  if tr ~= r.GetMasterTrack(p) then
    local main = r.GetMediaTrackInfo_Value(tr,"B_MAINSEND")
    local parent = r.GetParentTrack(tr)
    lines[#lines+1] = (parent and "Parent track " .. track_name(parent) or "Master send") ..
      (main == 1 and ": enabled." or main == 0 and ": disabled." or ": unknown.")
  end
  local hardware = r.GetTrackNumSends(tr,1)
  for _, cat in ipairs({0,-1,1}) do
    local count = cat == 1 and hardware or r.GetTrackNumSends(tr,cat)
    local label = cat == 0 and "Track send" or cat == -1 and "Receive" or "Hardware output"
    lines[#lines+1] = label .. " count: " .. count .. "."
    for i = 0,math.min(count,20)-1 do
      local ok,name
      if cat == -1 then ok,name = r.GetTrackReceiveName(tr,i)
      else ok,name = r.GetTrackSendName(tr,cat == 0 and hardware+i or i) end
      name = ok and type(name) == "string" and name:gsub("[%c]", " "):sub(1,180) or ""
      local words = label .. " " .. (i+1) .. ", " .. (name ~= "" and name or "Name unavailable")
      local vol = r.GetTrackSendInfo_Value(tr,cat,i,"D_VOL")
      local mute = r.GetTrackSendInfo_Value(tr,cat,i,"B_MUTE")
      local mode = r.GetTrackSendInfo_Value(tr,cat,i,"I_SENDMODE")
      if finite(vol) and vol >= 0 then
        words = words .. (vol == 0 and ", minus infinity decibels" or string.format(", %.1f decibels",20*math.log(vol,10)))
      end
      if mute == 1 then words = words .. ", muted" elseif mute == 0 then words = words .. ", unmuted" end
      local modes = {[0]="post fader", [1]="pre effects", [2]="post effects", [3]="post effects", [8]="pre receive"}
      if finite(mode) and modes[mode] then words = words .. ", " .. modes[mode] end
      lines[#lines+1] = words
    end
    if count > 20 then lines[#lines+1] = "First 20 " .. label:lower() .. " entries shown." end
  end
  return table.concat(lines,"\n")
end

local function execute(command)
  local p = r.EnumProjects(-1, "")
  if not p then mix, cursor, param_edit = nil, nil, nil; return "No REAPER project is open." end
  local tr = selected(p)
  -- Read-only background polls do not change explicit edit authorization.
  if not EDIT_COMMANDS[command] and command ~= "transport" and command ~= "compressor" then param_edit = nil end
  if command ~= "mixer" and command ~= "volume_up" and command ~= "volume_down"
    and command ~= "pan_left" and command ~= "pan_right" and command ~= "compressor"
    and command ~= "transport" then mix = nil end
  if command == "mixer" or command == "volume_up" or command == "volume_down"
    or command == "pan_left" or command == "pan_right" then
    return mixer_command(p, tr, command)
  elseif EDIT_COMMANDS[command] then
    mix = nil
    return param_edit_command(p, tr, command)
  elseif command == "param_first" or command == "param_next" or command == "param_prev" or command == "param_read" then
    mix = nil
    return param_cursor(p, tr, command)
  elseif command == "transport" then
    return transport_words(p)
  elseif command == "position" then
    return position_words(p)
  elseif command == "selection" then
    return range_words(p, false) .. " " .. range_words(p, true)
  elseif command == "items" then
    return selected_items(p)
  elseif command == "armed" then
    return armed_tracks(p)
  elseif command == "markers" then
    return marker_words(p)
  elseif command == "tempo" then
    return tempo_words(p)
  elseif command == "routing" then
    return routing_words(p,tr)
  elseif command == "status" then
    return project_name(p) .. ". " .. position_words(p)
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
