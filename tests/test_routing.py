import pytest

from domain.routing import DIFFERENCE, PERCENT_CHANGE, RATIO, SUM, route_operation


@pytest.mark.parametrize(
    "query, expected",
    [
        ("Berapa selisih laba bersih BBCA dan BBRI?", DIFFERENCE),
        ("Bandingkan total aset BBCA vs BBRI", DIFFERENCE),
        ("Mana yang lebih besar, kas BBCA atau BBRI?", DIFFERENCE),
        ("Berapa persen pertumbuhan pendapatan BBCA?", PERCENT_CHANGE),
        ("Hitung rasio utang terhadap ekuitas BBRI", RATIO),
        ("Jumlahkan kas BBCA dan BBRI", SUM),
    ],
)
def test_router_mendeteksi_pertanyaan_komparatif(query, expected):
    assert route_operation(query) == expected


@pytest.mark.parametrize(
    "query",
    [
        "Berapa kas BBCA?",
        "Tampilkan laba bersih BBRI",
        "Apa itu laporan keuangan?",
        "",
    ],
)
def test_router_membiarkan_pertanyaan_fakta_lewat(query):
    assert route_operation(query) is None
