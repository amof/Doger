# Translations

Doger is written in English and translated into French, Spanish, German, Italian, Dutch and Portuguese. A page is in the language its User chose on their Profile, otherwise in the browser's, otherwise in English. Shared pages follow the visitor's browser.

The first translations were made by an AI model and not yet read by a native speaker of each language: corrections are welcome.

## Correct a translation

The texts of each language are in one file, for French [locale/fr/LC_MESSAGES/django.po](../locale/fr/LC_MESSAGES/django.po): `msgid` is the English text, `msgstr` its translation. Change the `msgstr`, by hand or with an editor such as [Poedit](https://poedit.net), then compile the file Doger reads, `django.mo`, and commit both:

```sh
uv run python manage.py compilemessages --ignore .venv
uv run pytest doger/tests/test_translations.py
```

- Keep what is between `%(` and `)s` or between `{` and `}`, and the HTML tags, as they are. You can change their order.
- Do not use straight double quotes (`"`): some texts are inside HTML attributes. Use the language's own: « », „“, “”.
- `j M Y` and `j M` are the [formats of dates](https://docs.djangoproject.com/en/stable/ref/templates/builtins/#date), and `%(symbol)s%(amount)s` that of prices.

The commands need GNU gettext (`apt install gettext`, `brew install gettext`) and the settings in [development.md](development.md#run-it-locally).

## After changing texts in the code

Update every language's file, translate what is new or marked `fuzzy` (then remove that mark), and compile:

```sh
uv run python manage.py makemessages --all --no-wrap --add-location file
uv run python manage.py compilemessages --ignore .venv
```

## Add a language

1. Add its code and its own name to `LANGUAGES` in [doger/settings.py](../doger/settings.py).
2. Create its file, here for Polish: `uv run python manage.py makemessages -l pl --no-wrap --add-location file`.
3. Choose its words for the terms below and add them to the table, then translate the file and compile it.

No migration is needed, and the tests cover the new language by themselves.

## Terms

The words of the [glossary](../GLOSSARY.md) have one translation each, used everywhere. They take a capital only where the language wants one.

The Categories Doger starts with (Shelter, Kitchen…) are texts like any other, with the context `Category`: a User sees them in the language of the page until they rename them. If you change one of these translations, nothing changes in the database, where they are in English.

| English | French | Spanish | German | Italian | Dutch | Portuguese |
| --- | --- | --- | --- | --- | --- | --- |
| Gear | matériel | equipo | Ausrüstung | attrezzatura | uitrusting | equipamento |
| Gear Item | équipement | artículo | Ausrüstungsteil | articolo | uitrustingsstuk | artigo |
| Category | catégorie | categoría | Kategorie | categoria | categorie | categoria |
| Label | étiquette | etiqueta | Schlagwort | etichetta | label | etiqueta |
| Owned | possédé | en propiedad | im Besitz | posseduto | in bezit | adquirido |
| Wishlist | liste d’envies | lista de deseos | Wunschliste | lista dei desideri | verlanglijst | lista de desejos |
| Retired | retiré | retirado | ausgemustert | dismesso | afgedankt | retirado |
| Swap | échange | cambio | Tausch | scambio | wissel | troca |
| Usage | utilisation | uso | Nutzung | utilizzo | gebruik | utilização |
| Pack List | liste de matériel | lista de equipo | Packliste | lista attrezzatura | paklijst | lista de equipamento |
| Trek | trek | travesía | Tour | trek | tocht | trek |
| Planned | prévu | planificada | geplant | pianificato | gepland | planeado |
| Done | terminé | hecha | abgeschlossen | concluso | afgerond | concluído |
| Entry | ligne | entrada | Eintrag | voce | regel | entrada |
| Base Weight | poids de base | peso base | Basisgewicht | peso base | basisgewicht | peso base |
| Worn | sur soi | puesto | am Körper | addosso | gedragen | no corpo |
| Consumable | consommable | consumible | Verbrauch | consumabile | verbruik | consumível |
| Share Link | lien de partage | enlace para compartir | Freigabelink | link di condivisione | deellink | link de partilha |
| Archive | archive | archivo | Archiv | archivio | archief | arquivo |
| Profile | profil | perfil | Profil | profilo | profiel | perfil |
| Invitation | invitation | invitación | Einladung | invito | uitnodiging | convite |
| You | vous | tú | du | tu | je | formal, without “você” |
