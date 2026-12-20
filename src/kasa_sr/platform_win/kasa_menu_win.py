"""The Kasa menu as a real Windows menu (WinForms, as Kasa settings), opened in the middle of the screen with
its first item selected; it says nothing until you arrow, as menus do. Returns the chosen action, or None."""
from __future__ import annotations

import base64
import json
import subprocess
from typing import List, Optional

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$d = [Console]::ReadLine() | ConvertFrom-Json
$f = New-Object Windows.Forms.Form
$f.Text = 'Kasa menu'
$f.ShowInTaskbar = $false
$f.FormBorderStyle = 'None'
$f.StartPosition = 'CenterScreen'
$f.Size = New-Object Drawing.Size(1, 1)
$f.TopMost = $true
$menu = New-Object Windows.Forms.ContextMenuStrip
$menu.AccessibleName = 'Kasa'
function Add-Items($items, $entries) {
    foreach ($e in $entries) {
        $item = New-Object Windows.Forms.ToolStripMenuItem($e.label)
        $item.AccessibleName = $e.label.Replace('&', '')
        if ($e.checked) { $item.Checked = $true }
        if ($e.children) {
            Add-Items $item.DropDownItems $e.children
        } else {
            $id = $e.action
            $item.Add_Click({ [Console]::WriteLine($id); [Console]::Out.Flush(); $f.Close() }.GetNewClosure())
        }
        [void] $items.Add($item)
    }
}
Add-Items $menu.Items $d.entries
$menu.Add_Closed({ param($s, $e) if ($e.CloseReason -ne 'ItemClicked') { $f.Close() } })
$f.Add_Shown({
    $f.Activate()
    $menu.Show($f, (New-Object Drawing.Point(0, 0)))
    $menu.Items[0].Select()
    if ($d.selftest) {
        # Tests only: open the first submenu, report what the menu holds, then choose the last item.
        [Windows.Forms.Application]::DoEvents()
        $first = $menu.Items[0]
        $first.ShowDropDown()
        [Windows.Forms.Application]::DoEvents()
        [Console]::WriteLine('items=' + $menu.Items.Count + ';sub=' + $first.DropDownItems.Count + ';visible=' + $menu.Visible)
        $menu.Items[$menu.Items.Count - 1].PerformClick()
    }
})
[void] $f.ShowDialog()
"""


def _entries(entries) -> List[dict]:
    out = []
    for entry in entries:
        label, action = entry[0], entry[1]
        if isinstance(action, list):
            out.append({"label": label, "children": _entries(action)})
        else:
            out.append({"label": label, "action": action, "checked": bool(entry[2]) if len(entry) > 2 else False})
    return out


def open_menu(entries, selftest: bool = False) -> Optional[str]:  # pragma: no cover - Windows only
    script = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
    data = {"entries": _entries(entries), "selftest": selftest}
    proc = subprocess.run(["powershell.exe", "-NoProfile", "-STA", "-EncodedCommand", script],
                          input=(json.dumps(data, ensure_ascii=True) + "\n").encode("ascii"),
                          capture_output=True, timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        raise OSError("Kasa menu failed: " + proc.stderr.decode("utf-8", "replace")[-500:])
    chosen = proc.stdout.decode("utf-8-sig", "replace").strip().splitlines()
    if selftest:
        return "\n".join(chosen)
    return chosen[-1].strip() if chosen else None
