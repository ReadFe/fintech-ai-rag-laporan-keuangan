import json

import pytest

from domain.extraction import ExtractionError, parse_extraction


ROWS = [
    {
        "id": "bbca-pnl",
        "metadata": {
            "emiten": "BBCA",
            "label_id": "Laba bersih",
            "label_en": "Net profit",
            "periode_label": "Q3-2026",
            "unit": "juta IDR",
            "currency": "IDR",
            "kolom_current": "2026-09-30",
            "kolom_prior": "2025-09-30",
            "nilai_current": 45_215_827,
            "raw_current": "45.215.827",
            "nilai_prior": 40_000_000,
            "raw_prior": "40.000.000",
        },
    },
    {
        "id": "bbri-pnl",
        "metadata": {
            "emiten": "BBRI",
            "label_id": "Laba bersih",
            "label_en": "Net profit",
            "periode_label": "Q3-2026",
            "unit": "juta IDR",
            "currency": "IDR",
            "kolom_current": "2026-09-30",
            "kolom_prior": "2025-09-30",
            "nilai_current": 30_000_000,
            "raw_current": "30.000.000",
            "nilai_prior": 28_000_000,
            "raw_prior": "28.000.000",
        },
    },
]


def extraction_json(operands, operation="difference"):
    return json.dumps({"operation": operation, "operands": operands})


def test_parse_extraction_mengambil_nilai_dari_baris_bukan_dari_model():
    text = extraction_json(
        [
            {
                "id": "bbca-pnl",
                "field": "current",
                "raw": "45.215.827",
                "value": 999,
            },
            {
                "id": "bbri-pnl",
                "field": "current",
                "raw": "30.000.000",
                "value": 1,
            },
        ]
    )

    extraction = parse_extraction(text, ROWS, "difference")

    assert extraction.operation == "difference"
    assert [operand.value for operand in extraction.operands] == [
        45_215_827.0,
        30_000_000.0,
    ]
    assert extraction.operands[0].emiten == "BBCA"
    assert extraction.operands[0].label == "Laba bersih"
    assert extraction.operands[0].column == "2026-09-30"


def test_parse_extraction_menerima_code_fence_dan_field_nilai_current():
    text = "```json\n" + extraction_json(
        [
            {"id": "bbca-pnl", "field": "nilai_prior", "raw": "40.000.000"},
            {"id": "bbri-pnl", "field": "nilai_prior", "raw": "28.000.000"},
        ]
    ) + "\n```"

    extraction = parse_extraction(text, ROWS, "difference")

    assert [operand.field for operand in extraction.operands] == ["prior", "prior"]


@pytest.mark.parametrize(
    "text, operation",
    [
        ("bukan json", "difference"),
        ("[]", "difference"),
        (extraction_json([]), "difference"),
        (
            extraction_json(
                [
                    {"id": "bbca-pnl", "field": "current", "raw": "45.215.827"},
                ]
            ),
            "difference",
        ),
        (
            extraction_json(
                [
                    {"id": "tidak-ada", "field": "current", "raw": "1"},
                    {"id": "bbri-pnl", "field": "current", "raw": "30.000.000"},
                ]
            ),
            "difference",
        ),
        (
            extraction_json(
                [
                    {"id": "bbca-pnl", "field": "next", "raw": "45.215.827"},
                    {"id": "bbri-pnl", "field": "current", "raw": "30.000.000"},
                ]
            ),
            "difference",
        ),
        (
            extraction_json(
                [
                    {"id": "bbca-pnl", "field": "current", "raw": "99.999.999"},
                    {"id": "bbri-pnl", "field": "current", "raw": "30.000.000"},
                ]
            ),
            "difference",
        ),
        (
            extraction_json(
                [
                    {"id": "bbca-pnl", "field": "current", "raw": "45.215.827"},
                    {"id": "bbca-pnl", "field": "current", "raw": "45.215.827"},
                ]
            ),
            "difference",
        ),
        (
            extraction_json(
                [
                    {"id": "bbca-pnl", "field": "current", "raw": "40.000.000"},
                    {"id": "bbri-pnl", "field": "current", "raw": "30.000.000"},
                ],
                operation="ratio",
            ),
            "difference",
        ),
    ],
)
def test_parse_extraction_menolak_input_tidak_aman(text, operation):
    with pytest.raises(ExtractionError):
        parse_extraction(text, ROWS, operation)
