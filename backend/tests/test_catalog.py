from app import catalog


def test_every_catalog_loads_and_is_sorted_by_frequency():
    for name in (
        "conditions",
        "medications",
        "allergies",
        "labs",
        "encounter_types",
        "careplan_activities",
    ):
        items = catalog.load(name)
        assert items, name
        counts = [item.count for item in items]
        assert counts == sorted(counts, reverse=True), name


def test_search_matches_all_words_case_insensitive():
    results = catalog.search("conditions", "DIABETES type 2")
    assert results
    assert all("diabetes" in r.display.lower() and "type 2" in r.display.lower() for r in results)


def test_search_ranks_prefix_matches_first():
    results = catalog.search("labs", "hemoglobin")
    assert results[0].display.lower().startswith("hemoglobin")


def test_empty_query_returns_most_frequent():
    assert catalog.search("allergies", "", limit=3) == list(catalog.load("allergies")[:3])


def test_lab_items_carry_units():
    hba1c = catalog.lookup("labs", "4548-4")
    assert hba1c is not None and hba1c.unit == "%"
    assert catalog.lookup("labs", "does-not-exist") is None
