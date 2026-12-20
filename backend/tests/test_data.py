"""1-bosqich: ma'lumotlar bazasi to'g'ri qurilgan."""
import duckdb
import pandas as pd
import pytest

from app.config import settings
from app.search.drugs import DrugIndex
from app.textnorm import parse_number, translit_key


def test_duckdb_tables_have_source_and_fetched_at():
    con = duckdb.connect(str(settings.db_path), read_only=True)
    try:
        tables = [r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()]
        for t in ["pharmacies", "prices", "districts", "siat_indicators", "law_chunks", "law_docs", "osm_health"]:
            assert t in tables
            cols = [r[0] for r in con.execute(f'DESCRIBE "{t}"').fetchall()]
            assert "source" in cols, t
            assert "fetched_at" in cols, t
    finally:
        con.close()


def test_row_counts(store):
    assert len(store.df("pharmacies")) == 8065
    assert len(store.df("prices")) == 12732


def test_prices_numeric_and_currency(store):
    p = store.df("prices")
    for c in ["ceiling_price", "wholesale_uzs", "retail_uzs"]:
        assert pd.api.types.is_float_dtype(p[c]), c
        assert p[c].notna().mean() > 0.99, c
    assert set(p.currency.dropna()) <= {"UZS", "USD", "EUR", "RUB"}
    # chakana narx har doim so'mda va ulgurjidan katta yoki teng
    ok = p.dropna(subset=["wholesale_uzs", "retail_uzs"])
    assert (ok.retail_uzs >= ok.wholesale_uzs).mean() > 0.99


def test_region_counts_match_statistics_sheet(store):
    ph = store.df("pharmacies")
    stats = store.df("pharmacy_region_stats")
    counts = ph.groupby("region").size()
    for r in stats.itertuples():
        if r.region == "JAMI":
            assert r.pharmacies_count == len(ph)
        else:
            assert counts.get(r.region) == r.pharmacies_count, r.region


def test_siat_loaded(store):
    s = store.df("siat_indicators")
    assert {"population", "avg_wage", "hospitals", "polyclinics"} <= set(s.indicator)
    d = store.df("districts")
    assert d.soato.notna().all()
    assert d.population.notna().mean() > 0.98
    urgut = d[d.district == "Urgut"].iloc[0]
    assert urgut.population_people == 575900
    assert urgut.pharmacies_count == 104


def test_parse_spaced_numbers():
    assert parse_number("14 560") == 14560.0
    assert parse_number("20 092.80") == 20092.8
    assert parse_number("1 234 567,5") == 1234567.5


@pytest.mark.parametrize("a,b", [
    ("metformin", "метформин"), ("paratsetamol", "парацетамол"), ("Paracetamol", "ПАРАЦЕТАМОЛ"),
    ("amoksitsillin", "амоксициллин"), ("azitromitsin", "азитромицин"), ("omeprazol", "омепразол"),
])
def test_translit_keys_equal(a, b):
    assert translit_key(a) == translit_key(b)


@pytest.fixture(scope="module")
def drugs(store):
    return DrugIndex(store.df("prices"))


@pytest.mark.parametrize("q,expect", [
    ("metformin", "metformin"), ("Метформин", "metformin"), ("paratsetamol narxi", "paracetamol"),
    ("парацетамол", "paracetamol"), ("amoksitsillin", "amoksicilin"), ("ibuprofen tabletka", "ibuprofen"),
])
def test_drug_search_translit(drugs, q, expect):
    ms = drugs.find(q)
    assert ms, q
    assert ms[0].key.startswith(expect)
    assert len(ms[0].rows) > 0


def test_drug_search_registration_number(drugs, store):
    reg = store.df("prices").reg_number.dropna().iloc[100]
    ms = drugs.find(f"{reg} qaysi dori?")
    assert ms and ms[0].match_type == "reg"


def test_no_false_drug_in_business_question(drugs):
    assert drugs.find("Urgut tumanida dorixona ochsam bo'ladimi?") == []
    assert drugs.find("Dorixona ochish uchun litsenziya") == []


def test_geocode_precision_labels(store):
    ph = store.df("pharmacies")
    assert ph.lat.notna().all() and ph.lon.notna().all()
    assert set(ph.precision.dropna()) <= {"uy", "ko'cha", "MFY", "tuman"}
