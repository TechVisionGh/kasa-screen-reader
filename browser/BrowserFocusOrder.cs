/// <summary>Deterministic, bounded traversal of the browser chrome, tab strip and selected page.</summary>
internal static class BrowserFocusOrder
{
    internal static void AssignToolbarIndices(Control toolbar)
    {
        int index = 0;
        foreach (Control child in toolbar.Controls)
            child.TabIndex = index++;
    }

    // Enumerate the next available region first; permit a single return to the current region
    // if everything else is unavailable, without loading a tab or manufacturing key presses.
    internal static IEnumerable<int> NextRegions(int current, int direction, bool tabsAvailable, bool pageAvailable)
    {
        int step = direction < 0 ? -1 : 1;
        current = current is >= 0 and < 3 ? current : 0;
        for (int distance = 1; distance <= 3; distance++)
        {
            int candidate = (current + step * distance + 3) % 3;
            if (candidate == 1 && !tabsAvailable || candidate == 2 && !pageAvailable) continue;
            yield return candidate;
        }
    }
}
