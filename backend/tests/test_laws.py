"""2-bosqich: qonunlar bazasi va qidiruv."""
import pytest

from app.search.laws import LawIndex


@pytest.fixture(scope="module")
def laws(store):
    return LawIndex(store.df("law_chunks"), store.df("law_docs"))


def test_docs_verified_and_in_force(store):
    d = store.df("law_docs")
    assert len(d) >= 12
    assert d.in_force.all()
    assert d.url.str.startswith("https://lex.uz/").all()
    for key in ["law_medicines", "licensing_unified", "licensing_law", "registration", "certification",
                "referent_prices", "customs_code", "tax_code", "state_duty", "bhm_2026"]:
        assert key in set(d.doc_key), key


def test_chunks_have_required_fields(store):
    c = store.df("law_chunks")
    for col in ["doc_title", "article", "lang", "url", "fetched_at", "text"]:
        assert c[col].notna().all(), col
    assert set(c.lang) == {"uz", "ru"}
    assert c.url.str.contains("lex.uz/").all()


def test_license_requirements_query(laws):
    hits = laws.search("dorixona litsenziyasi uchun qanday talablar bor?", lang="uz", k=4)
    assert hits
    top = hits[0].chunk
    assert top["doc_key"] == "licensing_unified"
    assert top["article"].startswith("29-ilova")
    assert any("farmatsevt" in h.chunk["text"].lower() for h in hits)


def test_license_fee_query(laws):
    hits = laws.search("litsenziya uchun davlat boji qancha?", lang="uz", k=3)
    texts = " ".join(h.chunk["text"] for h in hits)
    assert "bazaviy hisoblash miqdorining 10 baravari" in texts


def test_russian_query_finds_relevant(laws):
    hits = laws.search("Какие требования к лицензии аптеки?", lang="ru", k=5)
    assert hits
    keys = {h.chunk["doc_key"] for h in hits}
    assert keys & {"licensing_unified", "licensing_law", "law_medicines"}


def test_annex_29_numbering_sequential(store):
    c = store.df("law_chunks")
    a = c[(c.doc_key == "licensing_unified") & (c.annex == "29") & (c.lang == "uz")]
    labels = sorted({int(x) for x in a.article_num})
    assert labels == list(range(1, len(labels) + 1))
    fee = a[a.article == "29-ilova, 6-band"].text.tolist()
    assert all("yig'im" in t for t in fee)  # jadval qatori "6. Hojatxona" 6-bandga aralashmagan


def test_bhm_value_from_text(store):
    from app.services.cost import official_values
    ov = official_values(store.df("law_chunks"))
    assert ov.bhm == 440000
    assert ov.app_fee_mult == 2 and ov.duty_mult == 10
    assert ov.min_area == 34
