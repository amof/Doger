# A Planned Trek shows its Pack List instead of copying it

Starting a Trek used to copy the Pack List's Entries, after which the two were independent. A Planned Trek was then a second list to keep up to date: the same Entries in the same editor, without the Target and the Swaps, and what was improved in one never reached the other. Now a Pack List is the reference a User keeps improving and a Trek is one time they took it out, so until the day after it starts a Trek has no contents of its own: it shows its list as it is. From then on it keeps what it had, because a record of what was carried must not change when the list does.

## Considered Options

- **Keep the copies and show how they differ from the list**, with buttons to take each difference one way or the other. It needs a screen to compare and merge, for the few who change a Trek and not its list.
- **Merge the two into one kind of list** with the states reference, planned and done. A reference never ends and a Done Trek never changes, so they would share a page and little else, and a list could not say which Treks it went on.
- **Drop Pack Lists and copy the last Trek.** Simpler, but there is no reference left to improve, nor a place for a list with no date, such as one imported from LighterPack.

## Consequences

- Something taken only once is added to the list, then removed from it, or noted once the Trek has left: its contents can be corrected until it is marked Done.
- A Trek's Entries are still rows of their own, kept equal to the list's when the list changes (`packing/contents.py`), so that ticks, Share Links and exports work as before and the Trek keeps its contents by simply no longer following.
- A Planned Trek whose contents differ from its list, from an older Doger or an older Archive, leaves its list rather than lose them.
