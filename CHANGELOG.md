# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/2.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.5.0] - 2026-12-24

### Added

- Doger can be used without authentik by more than the local admin: people sign in with a username and a password, beside authentik or instead of it. [The reasons](docs/adr/0007-doger-lets-people-in-too.md).
- A Users page for the local admin, from the Profile: who there is, how they sign in and when they last did, and nothing of their gear. Invite someone with a link that works once, for 7 days; make a link to reset a forgotten password; disable or delete someone.
- Anyone can register, when the local admin allows it. It is off by default, and at most 20 people an hour can.
- A limit to the space the photos of each User take, 500 MB unless the local admin changes it. Over it, new photos are refused and everything else goes on; the Profile says how much is used. The local admin has no limit.
- "Link authentik" on the Profile, for someone who has a password: they then sign in either way, and can disconnect it.
- "Change password" on the Profile. It signs out the other devices.

### Changed

- The sign-in page shows the password form at once, below "Sign in with authentik", rather than folded under "Local admin".
- A click on a Gear Item of the Gear page shows it beside the page on wide screens too, as on every other page, rather than selecting it. To select it, use its tick, or Ctrl- or Shift-click. With one selected, the panel leads to its page as well as to its form.
- Usernames ignore capitals at sign-in, unless two of them differ by capitals alone. A new one that differs from another only by capitals is refused, in Django's admin pages too.
- The Share Links of someone who is disabled stop working, until they are enabled again.
- Adding everything with a Label to a Pack List is faster, the more so when several Treks are planned from it.
- Lists & Treks opens much faster for someone with many Treks.
- An Archive to import can be as large as the photos a User may have, and 20 MB more, rather than 200 MB. That of the local admin has no limit. If your reverse proxy limits upload sizes, see [Your data](docs/install.md#your-data).

### Removed

- Gear Items and Categories are no longer in Django's admin pages: what a User has is private to them, from the local admin too.

### Fixed

- A first sign-in through authentik no longer fails when the username has an accent that authentik writes as a separate character, and someone else has the same one. Nor can anyone join any more with a username that only looks the same.
- With weights in ounces, saving a Gear Item or a Pack List no longer changes its weight or Target Base Weight by a gram or so when only something else was edited. A Gear Item of 1 g became one of 0 g.
- Ticking several boxes of a packing checklist quickly no longer shows some of them as not packed on a slow connection. A tick that could not be saved is taken back, with a message.
- When authentik hangs, Doger gives up after 10 seconds, rather than being unavailable to everyone, those with a password included.
- Importing a file that is not a LighterPack list, such as a spreadsheet, gets a message rather than an error page. A list with the line ends of old Macs is read.
- "Fetch details" reads pages whose address has accents, and those that declare an encoding that is not one for text.
- "Download all my data" no longer holds the whole file in memory, hundreds of megabytes with many photos: it is made on disk, and deleted once sent.
- "Fetch details" reads weights and prices with thousands, such as 1,200 g or 1.299,00, and weights in two units, such as 2 lb 3 oz. It finds a photo that the page gives a name.
- When the new dates of a Trek are refused, its page stays as it was, with the checklist, rather than showing the Trek as if it had those dates.
- Photos are deleted only once their Gear Item is: when that failed halfway, they were lost.
- A backup no longer fails when a photo is deleted while it runs.
- The page for a sign-in that failed shows what authentik says only to someone who was signing in, not any text put in a link.

## [0.4.0] - 2026-12-23

### Added

- Several Gear Items can be changed at once, on the Gear page: select them, then move them to a Category, set their status, or add and remove Labels, all with Undo. On wide screens a panel beside the gear does it, and Gear Items can be dragged onto its Categories; on phones, a bar at the bottom. A selection stays while you search for more.
- "Got it", on a Wishlist Gear Item: it becomes Owned. When it replaces another one, a window shows both weights and offers to retire the old one and to put the new one in its place in your Pack Lists. Done Treks keep what was carried, and one Undo takes it all back.
- The age of each Gear Item, in years since it was bought, and the average of what you own. Retired gear shows the year it was bought instead.
- The Gear page can be ordered by weight, name, nights out, price or age.
- Each Gear Item has a page to read: its photo, what Doger knows about it, the lighter ones set to replace it, the Pack Lists that take it, where it can be added or removed, and the Treks it went on, with those where it was not used.
- A click on a Gear Item, on any page, shows it beside that page (over it on phones). From a Pack List, or a Trek to mark Done, it is changed there: in the pack, Worn or Consumable, how many, removed, or swapped for a lighter one. Next and Previous, or J and K, go through the gear of the page. It is laid out as the form: the weight stands out on the colour of the status, and Edit stays in sight at the bottom.
- The rows of a Pack List say which Swap would save the most, and what often stays in the pack.
- A Trek can be looked at without opening it: its gear, what it waits for, its weights, and what changed since the Trek before with the same Pack List.
- "Mark Done" is on the page of Pack Lists and Treks, beside the Trek it is for.
- `DOGER_OIDC_ISSUER`, an optional setting for a provider in authentik whose Issuer mode is "Same identifier is used for all providers".

### Changed

- The Gear page shows cards with the whole photo, or the icon of the Category when there is none. The list is one click away, and Doger remembers which of the two you prefer.
- The Gear page opens on what is Owned and on the Wishlist together. Wishes have a dashed outline, come last in their Category, do not count in the weights, and say how many grams they would save. Retired gear has its own tab; a search says when it would find some there too.
- The panel beside the gear shows what it weighs by Category, and jumps to a Category. It takes the place of the four tiles; the number of Done Treks, their nights and distance are on the Profile.
- Searching the Gear page shows results as you type, ignores accents, and looks at notes and Labels too.
- The pages of Pack Lists and Treks are calmer: a row says what is taken and what it weighs, and opens its Gear Item. "Add gear" opens your gear, with photos and a search, in place of a long menu. Edit, Compare, Share Link, Export, Duplicate and Delete are under "⋯".
- Pack Lists and Treks, "All Treks" included, are one place. At the left stand the Pack Lists, each by a photo of gear the others do not take, then the Treks, each by its date: those ahead or to mark Done, then the latest ones. At the right, the chosen one: what it waits for, then its Treks by year. It opens on the list of the next Trek.
- The search of "All Treks" shows results as you type and ignores accents.
- Phones have no top bar and no footer any more: one moves around with the bar at the bottom, which has the logo too. The next Trek is on the page of Pack Lists and Treks, the version and the source code are at the end of the Profile.
- Gear without a photo shows the icon of its Category everywhere, shared pages included, rather than a letter.
- The form of a Gear Item has its own address, `/gear/<id>/edit/`, and leads back to its page once saved.
- That form is easier to read, and fits on one screen: the weight, how many you own, the status and the photo at the left, the rest at the right, in larger text. A click on the weight and you type the new one; + and − change how many, with what they weigh together. On phones Save stays at the bottom of the screen.
- A photo can be dropped on the form, and shows before it is saved.
- The form asks before you leave it with changes that are not saved.
- The page of a Gear Item is laid out as its form: what it weighs on the colour of its status, which it now says when it is Owned too, and the photo at the left, the rest at the right.
- The Categories page is calmer: a row is an icon, a name, how many Gear Items it holds and what the Owned ones weigh. A click on a name and you type the new one. Drag a Category by its handle to move it, or press ↑ and ↓ there; Rename, Move and Delete are under "⋯".
- The Profile opens on the preferences and your data; the numbers come after, in fewer and larger cards. The file to import can be dropped on it, and deleting the account is folded away.
- On the Gear page, the cards of a row line up: their weights stand at the same height, whatever the length of the names. "Got it" is beside the weight, and the price of a wish beside its brand.
- Titles have the same size on every page, and no text is smaller than 12 pixels.
- The import from LighterPack takes a CSV file dropped on it, and shows which one is chosen. On phones, what becomes of each row is chosen below it, over the whole width.
- A Gear Item has a Category, a brand and a model, which is what was called its name. The former Model, for a size, a version or a colour, is gone: upgrading moves what it held to the first line of the Notes, and so does importing an older Archive. Pack Lists, Treks and shared pages show the brand alone under each Gear Item. Descriptions imported from LighterPack go to the Notes; the export has the brand alone as description.
- The issuer that authentik announces must be the one its address is built from, or `DOGER_OIDC_ISSUER`. Otherwise signing in through authentik is refused, and the log says which issuer it found.

### Fixed

- Changing an Entry of a Pack List no longer adds the rows of the "Base Weight by Category" table among the Entries, until the page was loaded again.
- Gear Items are links in statistics, comparisons, Pack Lists and Treks, where some were plain text.
- The form of a Gear Item says why it refuses Labels, when they are too long together.
- On phones, the buttons to add a Gear Item no longer run off the screen, nor does the form to import from LighterPack.
- The Categories page shows Categories in their order. Moving one changed the Gear page alone.
- The import from LighterPack says why it refuses an empty file.
- A photo found by “Fetch details” still shows when the form is refused.
- A Trek marked Done the day it starts, such as a day hike, no longer keeps a Wishlist Gear Item you chose to remove from it, when you had bought another one.
- Undo of an Entry removed from a Pack List puts it back in the Planned Treks of that list too, without opening the list first.
- A Planned Trek put in a Pack List shows what is in that list at once, on its Share Link too, rather than once it is opened.
- Importing an Archive adds all of what has the same name in it, such as two Gear Items of the same brand and model, or two Pack Lists: the second one was left out, and its Entries went to the first. What you had before still stays as it is, and importing the same file twice still changes nothing.
- Descriptions imported from LighterPack are no longer cut after 150 characters.
- Enter, in the form of a new Gear Item, saves it, rather than saving it and opening an empty form.
- Looking at the Treks of a Pack List no longer makes other Users' changes wait.

## [0.3.0] - 2026-12-18

### Added

- Doger speaks French, Spanish, German, Italian, Dutch and Portuguese besides English. Pages follow the browser's language, shared pages too, unless the User chooses one on their Profile. Weights, prices and dates are written as the language does, and so are the names of the Categories Doger starts with, until the User renames them. [docs/translations.md](docs/translations.md) explains how to correct a translation or add a language.
- A Pack List has a Treks page: where it went, and how its gear and its Base Weight evolved. Treks in a row with the same gear share one line, so that it stays short however many there are.
- "All Treks", a journal of every Trek by year, with a search in names and notes. It opens from the Pack Lists page, from a Gear Item ("38 Treks"), from a year on the Profile.
- The next Trek is at the top of every page during the 30 days before it starts: one tap to its checklist.
- "Compare", on a Pack List's page, puts it beside another one: the difference in Base Weight, then the gear that makes it, Category by Category. Gear is also different when it is not taken in the same number, or is Worn in one list and packed in the other.
- A Gear Item's page says which Pack Lists it is in and which Treks it went on.
- Once back from a Trek, "Not used" marks what stayed in the pack the whole time, if you like. The statistics of the Pack List then show what was carried but not used, on at least two Treks and half of the times.
- A Trek without a Pack List can be put in one, or make a new one from what it carried.

### Changed

- A Planned Trek shows its Pack List as it is, instead of a copy made when it started: what you change in the list is in the checklist, and what you ticked stays ticked. From the day after it starts, the Trek keeps what it had, and you can correct it until you mark it Done. [The reasons](docs/adr/0006-a-planned-trek-shows-its-pack-list.md). When upgrading, or importing an older Archive, a Planned Trek whose contents you had changed keeps them, without a Pack List.
- Pack Lists and Treks are on one page, side by side, under one entry of the menu, “Lists & Treks”. Treks are planned from their Pack List.
- Doger opens on Lists & Treks once you have a Pack List; until then, on Gear, which now has its own address, `/gear/`.
- A Trek's page is laid out as its Pack List's, with the weights beside the Entries: boxes to tick before it leaves, the editor once back, read-only when Done.
- "Import from LighterPack" is in the New Pack List window.
- The theme is now chosen on the Profile, with the other preferences: light, dark or same as the device. Shared pages, which have no Profile, get a switch with three icons that shows which one is in use.
- The top bar shows your name next to your initial, with more contrast, and Sign out looks like a button.

### Removed

- "What Treks did" on the statistics page: it counted every Trek since the beginning, so it advised removing whatever was new in the list. "Carried but not used" takes its place.

### Fixed

- On phones, the Categories page no longer goes past the edge of the screen.
- On phones, the Entries of a Pack List or a Trek no longer go past the edge of the screen: each one takes two lines, its name and weight, then its buttons.
- The Export, Duplicate and Delete buttons of a Pack List stay aligned in the languages with longer words.
- The username field of "Delete my account" looks like the other fields, in dark mode too.

## [0.2.0] - 2026-12-17

### Added

- The Release workflow creates the version tag when it does not exist, on the commit it releases and once its tests pass, and checks that the image it publishes shows that tag as its version.
- Dependabot proposes updates to the Python packages, GitHub Actions and Docker base images every week, and a weekly Audit workflow fails when a locked Python package has a known vulnerability.
- Users can delete their account, with all their Gear Items, photos, Pack Lists and Treks, from their Profile, after typing their username. An admin account is deleted from the admin pages instead.
- When a new version changes the database, Doger backs it up before migrating it, to `/data/backups/before-migrating-*.tar.gz` (the 3 newest are kept, apart from the other backups), and does not start if that backup fails. The install guide explains how to upgrade and how to go back.

### Changed

- The code is reorganised, with no change for Users: shared tools in `doger/`, each piece of logic in the app whose data it reads, and in every app the views in `views/`, the forms in `forms.py` and the routes in one `urls.py`.
- CI also runs the ruff linter; shared test fixtures are no longer imported from one app's tests into another's.
- The install guide shows how to have the reverse proxy compress Doger's pages, to about a tenth of their size.
- In the Pack List and Trek editors, changing an Entry sends back its row, its Category's weight and the summary instead of the whole editor: 8 KB instead of 92 KB for a list of 40 Entries. Adding Entries sends back the Entries only, and the Share Link switch only itself.
- The Pack Lists and Treks pages make the same few database queries however many lists and Treks there are.
- Lists show each photo from a 112 px thumbnail, made on first use and kept next to the photo, instead of the 1000 px photo: about 1 to 5 KB instead of about 90 KB each, so a first visit to an inventory of 60 photos loads a few hundred KB instead of 5 MB. Shared pages too.
- Each server thread keeps its database connection between requests, for up to 10 minutes, instead of opening one for every page and photo.

### Fixed

- A User who has Gear Items can be deleted, from the admin too; a Category that holds Gear Items still cannot be deleted on its own.
- Importing a large archive no longer makes other Users' changes fail with "database is locked": its photos are processed before the database is locked. If a change still waits too long, Doger answers "Doger is busy, try again in a moment" (503) rather than an error page.
- Submitting the setup page twice, with a double-click, creates one admin, not two or an error.
- Fetch details gives up after 20 seconds for the page and its image together, slow name lookups included, rather than 20 seconds each; at most two fetches run at once in each server process, so slow sites can no longer take every server thread.
- An archive with a value of the wrong type for an Entry's Gear Item or for a date is refused with "Nothing was imported" instead of an error page.
- Fetch details on a page whose product data is nested thousands of levels deep fills what it can instead of answering with an error page.
- A damaged image is refused as "not an image Doger can read" in the Gear Item form, an archive and Fetch details, instead of an error page.
- Doger starts with `.env.example` copied as it is and only `DOGER_SECRET_KEY` filled in: the example no longer sets the authentik discovery URL without its client. The authentik settings now point to `docs/install.md`, where the guide moved.
- Doger refuses to start with a `DOGER_DEFAULT_CURRENCY` Users cannot choose, such as `JPY`, instead of giving new Users a currency their Profile could not save.
- A Swap puts only a lighter Gear Item in a Pack List, as the statistics page offers, even from a hand-made request.
- Images fetched for a Gear Item form that was never saved are deleted after a day, for every User, by Fetch details and by each backup; deleting a User deletes theirs at once.
- Deleting a Gear Item forgets the Labels no Gear Item carries any more, as saving one already did, so they leave the inventory filter and the suggestions.
- A backup that fails, on a full disk for example, deletes its unfinished file; what a killed backup leaves, its unfinished file and its copy of the database, is deleted by the next backup a day later.
- The container no longer logs "Control server error: Permission denied: '/home/doger'" at every start: gunicorn's control socket, which Doger does not use, is off.
- Fetch details reads a product page in the encoding it declares (its Content-Type header or a `<meta>` tag), as a browser would: names from shops in Latin-1 or Windows-1252 no longer come out garbled.
- Names that differ only in the case of an accented letter, such as "Équipement" and "équipement", count as the same: a Category is no longer added twice from the Categories page or a LighterPack import, and an Archive no longer adds a second copy of such Categories, Gear Items, Pack Lists and Treks.
- A click in the editor once the session has expired opens the sign-in page, then comes back, instead of showing the sign-in page inside the editor.
- Before setup, only `/healthz` itself is open, not every address starting with it.

### Security

- Doger asks authentik again 12 hours after each sign-in through it, so someone disabled or removed in authentik loses access within 12 hours, instead of keeping it as long as their session lasted (2 weeks).
- After signing out, Doger offers to sign out of authentik too.

## [0.1.0] - 2026-12-16

The first release of Doger as a self-hosted web app, the successor of the Doger desktop app (whose tags, up to v0.1.0-RC3, belong to that earlier history). The words used below are defined in [GLOSSARY.md](GLOSSARY.md).

### Added

- Sign-in through authentik (OpenID Connect), with a first-run setup page that creates a Local Admin signing in with a password.
- Gear inventory: Gear Items grouped by Category, with brand, model, weight, quantity owned, price, purchase date, product URL, notes, a photo and Labels; Owned, Wishlist and Retired statuses; Categories the User can add, rename, reorder and delete.
- Fill a Gear Item from a product page: name, brand, weight, price and photo fetched from the shop's page.
- Weights in metric or imperial units and prices in the User's currency, set on the Profile.
- Pack Lists and their editor: Entries marked Worn or Consumable, Base Weight with a breakdown by Category, every Gear Item with a Label added in one step, Duplicate.
- A statistics page for each Pack List: Target Base Weight, Swaps to lighter Gear Items, what the Done Treks copied from the list carried, heaviest Entries, small stuff and data problems.
- Treks: Planned Treks copied from a Pack List with a packing checklist, marked Done to freeze their weights; Usage of each Gear Item counted from Done Treks.
- Share Links for Pack Lists and Treks: read-only, never showing prices or notes, revocable.
- Import LighterPack lists as Pack Lists, and export Pack Lists and Treks to LighterPack.
- A Profile with statistics about the User's gear and Treks, and an Archive to download all one's data and import it again.
- Snackbars with Undo for deletions, a loading line, a navigation bar at the bottom on phones, dark mode, and the contrast and tap-target rules met.
- A Docker image published to `ghcr.io/amof/doger`, a `backup` command, and the version in every page footer.
- The Apache License 2.0, with a NOTICE file that redistributions must keep to credit Doger.

### Security

- A Content-Security-Policy on every page; requests larger than allowed are refused before they are read.
- Password sign-in locks an account for 15 minutes after 5 wrong passwords.
- Fetching product pages refuses private addresses (NAT64 included) and gives up after 20 seconds.
- Only common photo formats are opened, and oversized images are refused before decoding.
- CSV exports neutralise cells that spreadsheets would run as formulas.
- `compose.yaml` publishes port 8000 on `127.0.0.1` only by default.

[Unreleased]: https://github.com/amof/Doger/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/amof/Doger/releases/tag/v0.5.0
[0.4.0]: https://github.com/amof/Doger/releases/tag/v0.4.0
[0.3.0]: https://github.com/amof/Doger/releases/tag/v0.3.0
[0.2.0]: https://github.com/amof/Doger/releases/tag/v0.2.0
[0.1.0]: https://github.com/amof/Doger/releases/tag/v0.1.0
