from dos2builder import wiki


def test_page_url_uses_plus_for_spaces():
    assert wiki.page("Thick of the Fight") == "https://divinityoriginalsin2.wiki.fextralife.com/Thick+of+the+Fight"


def test_page_url_escapes_apostrophes():
    assert wiki.page("Gawin's Robe").endswith("/Gawin%27s+Robe")


def test_search_is_limited_to_the_wiki():
    assert "site%3Adivinityoriginalsin2.wiki.fextralife.com" in wiki.search("Bloodlust")


def test_unique_item_has_english_name():
    assert wiki.item_english("Жажда крови") == "Bloodlust"
