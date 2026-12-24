"""Doger in other languages: the catalogues in locale/ are complete, and each page speaks the right one."""

import datetime
import gettext
import re
import shutil
from decimal import Decimal

import polib
import pytest
from django.conf import settings
from django.core.management import call_command
from django.utils import timezone, translation

from doger import js_texts
from doger.units import format_money, format_weight
from gear.models import DEFAULT_CATEGORIES, Category, category_key, fallback_category
from packing.models import PackList, Trek, TrekEntry

LANGUAGES = [code for code, _name in settings.LANGUAGES if code != "en"]
PLACEHOLDERS = re.compile(r"%\(\w+\)s|%%|\{\w+\}|</?[a-z]+[^>]*>")
NBSP = "\u00a0"


def catalogue(language):
    return settings.BASE_DIR / "locale" / language / "LC_MESSAGES" / "django.po"


def translations(entry):
    """[(English, its translation)], one for each plural form."""
    if not entry.msgid_plural:
        return [(entry.msgid, entry.msgstr)]
    return [(entry.msgid if form == 0 else entry.msgid_plural, text) for form, text in entry.msgstr_plural.items()]


# ---------- the catalogues ----------

@pytest.mark.parametrize("language", LANGUAGES)
def test_every_text_is_translated_with_its_placeholders_and_tags(language):
    po = polib.pofile(str(catalogue(language)))

    assert [e.msgid for e in po.untranslated_entries() + po.fuzzy_entries()] == []
    for entry in po:
        for english, text in translations(entry):
            assert sorted(PLACEHOLDERS.findall(text)) == sorted(PLACEHOLDERS.findall(english)), text
            # {% translate %} is also used inside HTML attributes, where a straight quote would end them.
            assert '"' not in re.sub(r"<[^>]*>", "", text), text


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_compiled_catalogue_is_up_to_date(language):
    """Else: uv run python manage.py compilemessages --ignore .venv"""
    with open(catalogue(language).with_suffix(".mo"), "rb") as f:
        compiled = gettext.GNUTranslations(f)
    for entry in polib.pofile(str(catalogue(language))):
        if entry.msgid_plural:
            continue  # looked up by number; the file is compiled whole, so the other texts tell
        found = compiled.pgettext(entry.msgctxt, entry.msgid) if entry.msgctxt else compiled.gettext(entry.msgid)
        assert found == entry.msgstr


@pytest.mark.skipif(not shutil.which("xgettext"), reason="needs GNU gettext")
def test_the_catalogues_hold_every_text_of_the_code(settings, tmp_path, monkeypatch):
    """Else: uv run python manage.py makemessages --all --no-wrap --add-location file, then translate what is new."""
    # On a copy: makemessages writes to the locale folder of the current one.
    for folder in ("accounts", "doger", "gear", "instance", "packing", "templates"):
        shutil.copytree(settings.BASE_DIR / folder, tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__", "tests"))
    monkeypatch.chdir(tmp_path)
    settings.LOCALE_PATHS = [tmp_path / "locale"]
    call_command("makemessages", locale=["fr"], verbosity=0)

    def texts(path):
        return {(e.msgctxt, e.msgid, e.msgid_plural) for e in polib.pofile(str(path)) if not e.obsolete}

    used = texts(tmp_path / "locale/fr/LC_MESSAGES/django.po")
    for language in LANGUAGES:
        assert texts(catalogue(language)) == used, language


def test_every_text_of_the_script_is_listed():
    script = (settings.BASE_DIR / "static/doger/doger.js").read_text(encoding="utf-8")
    script = re.sub(r"^\s*//.*$", "", script, flags=re.M)

    assert set(re.findall(r'\bt\(\s*"(.*?)"', script)) == set(js_texts.texts())


# ---------- which language ----------

@pytest.mark.django_db
def test_pages_follow_the_browser_by_default(signed_in):
    page = signed_in.get("/", headers={"accept-language": "fr-BE,fr;q=0.9,en;q=0.5"}).content.decode()

    assert '<html lang="fr">' in page and "<h1>Matériel</h1>" in page
    assert '<html lang="en">' in signed_in.get("/", headers={"accept-language": "ja"}).content.decode()


@pytest.mark.django_db
def test_the_language_chosen_on_the_profile_wins_at_once(signed_in, hiker):
    response = signed_in.post("/auth/me/", {"language": "es", "units": "metric", "currency": "EUR"}, follow=True,
                              headers={"accept-language": "fr"})

    page = response.content.decode()
    hiker.refresh_from_db()
    assert hiker.language == "es"
    assert '<html lang="es">' in page and "Preferencias guardadas." in page
    assert '<option value="es" selected>Español</option>' in page


@pytest.mark.django_db
def test_a_language_doger_does_not_have_is_refused_or_ignored(signed_in, hiker):
    signed_in.post("/auth/me/", {"language": "xx", "units": "metric", "currency": "EUR"})
    hiker.refresh_from_db()
    assert hiker.language == ""

    hiker.language = "xx"  # one an older or newer Doger had
    hiker.save()
    assert '<html lang="en">' in signed_in.get("/").content.decode()


@pytest.mark.django_db
def test_a_shared_page_speaks_its_visitors_language(client, hiker):
    hiker.language = "fr"
    hiker.save()
    pack_list = PackList.objects.create(owner=hiker, name="Solo")
    pack_list.share()

    page = client.get(f"/s/{pack_list.share_token}/", headers={"accept-language": "de"}).content.decode()

    assert '<html lang="de">' in page and "Diese Liste ist leer." in page


# ---------- what is in it ----------

@pytest.mark.django_db
@pytest.mark.parametrize("language", LANGUAGES)
def test_every_page_renders(signed_in, hiker, other, make_item, language):
    hiker.language = language
    hiker.save()
    tent = make_item("X-Mid 1", weight_grams=1240, price=Decimal("260"))
    make_item("Tent 2", weight_grams=700, status="wishlist", replaces=tent)
    pin = make_item("Pin", weight_grams=0, status="retired")
    pack_list = PackList.objects.create(owner=hiker, name="Solo", target_base_weight_grams=900)
    day = datetime.date(2026, 7, 12)
    soon = timezone.localdate() + datetime.timedelta(days=9)
    ahead, back, done, older, unfiled = (
        Trek.objects.create(owner=hiker, name=name, start_date=start, end_date=start + datetime.timedelta(days=2),
                            distance_km=Decimal("12.5"), status=status, source_pack_list=source)
        for name, start, status, source in (
            ("Next", soon, "planned", pack_list), ("Back", day, "planned", pack_list), ("Past", day, "done", pack_list),
            ("Older", day, "done", pack_list), ("Alone", soon, "planned", None)))
    for container in (pack_list, back, done, older, unfiled):
        container.entries.create(gear_item=tent, quantity=2)
        container.entries.create(gear_item=pin)
    TrekEntry.objects.filter(trek__in=(done, older)).update(unused=True)

    pages = ["/gear/", "/gear/?status=retired", "/gear/new/", f"/gear/{tent.pk}/", f"/gear/{tent.pk}/edit/", f"/gear/{tent.pk}/delete/",
             "/categories/",
             f"/categories/{tent.category_id}/delete/", "/lists/", f"/lists/{pack_list.pk}/",
             f"/lists/{pack_list.pk}/stats/", f"/lists/{pack_list.pk}/treks/", "/lists/import/", "/treks/",
             f"/treks/?gear={tent.pk}", "/treks/?year=1999", *(f"/treks/?trek={t.pk}" for t in (ahead, back, done, unfiled)),
             f"/treks/{ahead.pk}/", f"/treks/{back.pk}/",
             f"/treks/{unfiled.pk}/entries/", f"/treks/{done.pk}/", f"/treks/{done.pk}/delete/", "/auth/me/"]
    for url in pages:
        response = signed_in.get(url)
        assert response.status_code == 200, url
        assert f'<html lang="{language}">' in response.content.decode(), url
    hiker.set_password("a long enough password")  # a Local User, and the Local Admin
    hiker.is_superuser = True
    hiker.save()
    signed_in.force_login(hiker)
    for url in ("/auth/me/", "/auth/me/password/", "/auth/users/", f"/auth/users/{other.pk}/delete/"):
        assert signed_in.get(url).status_code == 200, url
    for url in (f"/gear/{tent.pk}/sheet/?from=list-{pack_list.pk}", f"/gear/{tent.pk}/sheet/?from=trek-{ahead.pk}",
                f"/lists/{pack_list.pk}/entries/new/"):  # parts of a page
        assert signed_in.get(url).status_code == 200, url


@pytest.mark.django_db
def test_styles_keep_the_decimal_point(signed_in, hiker, make_item):
    """A bar 33,3 wide is not valid CSS."""
    hiker.language = "fr"
    hiker.save()
    pack_list = PackList.objects.create(owner=hiker, name="Solo")
    pack_list.entries.create(gear_item=make_item(weight_grams=900))
    pack_list.entries.create(gear_item=make_item("Pan", "Kitchen", weight_grams=300))

    assert "* 33.3 / 100)" in signed_in.get(f"/lists/{pack_list.pk}/").content.decode()


@pytest.mark.parametrize("language, weight, price", [
    ("en", "1.24 kg", "€1,234.50"),
    ("fr", "1,24 kg", f"1{NBSP}234,50{NBSP}€"),
    ("de", "1,24 kg", f"1.234,50{NBSP}€"),
    ("nl", "1,24 kg", f"€{NBSP}1.234,50"),
])
def test_weights_and_prices_are_written_as_the_language_does(language, weight, price):
    with translation.override(language):
        assert format_weight(1240) == weight
        assert format_money(Decimal("1234.5")) == price


def category_names(client, language):
    page = client.get("/categories/", headers={"accept-language": language}).content.decode()
    return re.findall(r'name="name" value="(.*?)" maxlength', page)


@pytest.mark.django_db
def test_the_default_categories_follow_the_language_until_renamed(signed_in, hiker):
    assert category_names(signed_in, "fr")[:2] == ["Abri", "Couchage"]
    assert category_names(signed_in, "de")[:2] == ["Unterkunft", "Schlafsystem"]

    shelter, sleep = hiker.categories.all()[:2]
    signed_in.post(f"/categories/{shelter.pk}/rename/", {"name": "Tentes"}, headers={"accept-language": "fr"})
    # "Rename" pressed on the French name as it is: still the default one.
    signed_in.post(f"/categories/{sleep.pk}/rename/", {"name": "Couchage"}, headers={"accept-language": "fr"})

    assert category_names(signed_in, "de")[:2] == ["Tentes", "Schlafsystem"]


@pytest.mark.django_db
def test_a_default_category_cannot_be_added_again_in_another_language(signed_in, hiker):
    page = signed_in.post("/categories/", {"name": "Kitchen"}, headers={"accept-language": "fr"}).content.decode()

    assert "Vous avez déjà une catégorie nommée « Cuisine »" in page.replace(NBSP, " ")
    assert hiker.categories.count() == len(DEFAULT_CATEGORIES)


@pytest.mark.django_db
def test_the_default_misc_is_found_in_any_language(hiker):
    hiker.categories.filter(name="Misc").update(name="Divers")

    assert fallback_category(hiker.categories.all()).name == "Divers"
    assert fallback_category(Category.objects.none()) is None


def test_no_default_category_has_the_name_of_another_one():
    """In any two languages: it would be shown as the wrong one."""
    places = {}
    for language in ["en", *LANGUAGES]:
        with translation.override(language):
            for place, name in enumerate(DEFAULT_CATEGORIES):
                assert places.setdefault(category_key(str(name)), place) == place, (language, str(name))
                assert category_key(str(name)) == place, (language, str(name))
