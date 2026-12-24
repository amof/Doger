# Doger

A self-hosted inventory of a hiker's trekking gear: what they own, what they pack for an outing, and how much each piece gets used.

## Language

### Gear

**User**:
A person who signs in to Doger; each User owns their own Gear, Pack Lists and Treks, private to them.
_Avoid_: Member; Account, except in texts about signing in, joining and deleting, where people expect it ("Create an account")

**Local User**:
A User who signs in with a username and a password kept by Doger, rather than through authentik.
_Avoid_: Password user, internal user

**Local Admin**:
The Local User created on the setup page, who also manages the installation and keeps it reachable when authentik is not.
_Avoid_: Superuser, root, break-glass account

**Invitation**:
A link the Local Admin makes and sends to someone so they can become a Local User; it works once, expires, and can be revoked.
_Avoid_: Sign-up link, Share Link (which shows a list and lets nobody in)

**Profile**:
A User's own page, showing statistics about their Gear Items and Treks and how Doger shows them weights, prices and texts.
_Avoid_: Account page, Preferences, Settings

**Gear Item**:
A physical piece of equipment a User owns, such as a tent, a stove or a jacket.
_Avoid_: Item, product, equipment, stuff

**Category**:
A User-editable group that each Gear Item is filed under, such as Shelter or Kitchen; it belongs to the Gear Item, not to a Pack List. The ones Doger starts with are shown in the language of the page until renamed.
_Avoid_: Type, section

**Label**:
A free-form tag a User puts on Gear Items to mark a facet that cuts across Categories, such as "winter" or "rain"; a Gear Item may have any number of Labels, and Labels never affect weight totals.
_Avoid_: Tag, category

**Owned**:
The status of a Gear Item the User currently has.

**Wishlist**:
The status of a Gear Item the User is considering buying; it can be put in a Pack List to see its effect on weight.
_Avoid_: Desired

**Retired**:
The status of a Gear Item the User no longer has (sold, broken, lost); it stays in Trek history but is out of the inventory.
_Avoid_: Archived, deleted

**Age**:
How many whole years ago a Gear Item was bought. A Wishlist one has none; a Retired one shows the year it was bought, as Doger does not know when it was retired.
_Avoid_: Wear, lifetime

**Swap**:
A lighter **Gear Item** the User has set to replace another one they carry; a Swap is free when the lighter one is already **Owned**.
_Avoid_: Upgrade, alternative, replacement

**Usage**:
How much a Gear Item has been used, counted only from Done Treks: number of Treks, nights out, and distance.

### Packing

**Pack List**:
The reference list of what a User brings for one kind of outing, such as "Summer 3-day solo"; they keep improving it, and take it out on any number of Treks.
_Avoid_: Gear list, checklist, loadout, template

**Trek**:
One time a User took a Pack List out, with its dates. Until it leaves it shows the list as it is; from then on it keeps what was carried, whatever becomes of the list.
_Avoid_: Trip, hike, list

**Planned**:
The status of a Trek not done yet; until it leaves, its Pack List serves as the packing checklist.

**Done**:
The status of a Trek that happened; only Done Treks count toward Usage.

**Entry**:
One line of a Pack List or Trek: a Gear Item, how many of it are taken, and whether it is Worn or Consumable; the same Gear Item may have several Entries in one list (one pair of socks Worn, two packed).
_Avoid_: Line item, row

**Contents**:
The Entries of a Pack List or Trek, taken together. Until it leaves, a Trek has the Contents of its Pack List.
_Avoid_: Items, gear

**Base Weight**:
The weight of everything carried in the pack that is neither Worn nor Consumable.
_Avoid_: Pack weight, dry weight

**Target Base Weight**:
The **Base Weight** a User aims for with one **Pack List**; each Pack List may have its own, or none.
_Avoid_: Goal, weight class, limit

**Worn**:
Said of an entry in a Pack List or Trek carried on the body rather than in the pack; the same Gear Item may be Worn on one Trek and packed on another.
_Avoid_: Self, on body

**Consumable**:
Said of an entry in a Pack List or Trek that is used up during the outing, such as food, fuel or water.
_Avoid_: Disposable

**Share Link**:
A read-only public link to a Pack List or Trek that anyone can open without signing in; it never shows prices or notes and can be revoked.
_Avoid_: Public list, export

**Archive**:
One file holding everything a User has in Doger (Gear Items with their photos, Pack Lists, Treks), downloaded from their Profile; importing it adds what the User does not have yet and changes nothing else.
_Avoid_: Backup (the whole installation, made by the `backup` command), dump
