import pytest
from app.agents.checker_rules import verify_checker_rules
from app.schemas.contracts import DraftRef, SourceRef, CodeCalculations, CheckerOutputPayload

PAGE_TEXTS = {
    "DOC01": {
        1: "Kontrak ini memiliki limit sebesar Rp 17.000.000 untuk pengadaan jasa.",
        2: "Vendor: PT Maju Jaya. Alamat: Jakarta."
    },
    "INV01": {
        1: "Invoice INV-001. Total Tagihan: Rp 18.500.000. Subtotal: Rp 16.666.667. PPN: Rp 1.833.333."
    }
}

def _valid_kwargs(payment_total=18_500_000, amount_for_limit=18_500_000, contract_limit=17_000_000,
                  subtotal=None, tax=None):
    calc = CodeCalculations(
        invoice_total=payment_total,
        contract_limit=contract_limit,
        difference=amount_for_limit - contract_limit,
        exceeds_contract=amount_for_limit > contract_limit,
        approval_threshold=10_000_000,
        approval_required=payment_total > 10_000_000,
    )
    return dict(
        draft=DraftRef(draft_id="D", draft_type="email", content="Total Rp 18.500.000"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit sebesar Rp 17.000.000")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=payment_total,
        amount_for_limit=amount_for_limit,
        contract_limit=contract_limit,
        subtotal=subtotal,
        tax=tax,
    )


# --- T01 sampai T14 (asli) dijamin pass ---

def test_T01_valid_I01():
    # 18.5jt pay vs 17jt limit.
    calc = CodeCalculations(
        invoice_total=18_500_000,
        contract_limit=17_000_000,
        difference=1_500_000,
        exceeds_contract=True,
        approval_threshold=10_000_000,
        approval_required=True
    )
    kwargs = dict(
        draft=DraftRef(draft_id="D01", draft_type="email",
                       content="Total tagihan Rp 18.500.000 melebihi limit Rp 17.000.000 dengan selisih Rp 1.500.000. Perlu persetujuan karena di atas Rp 10.000.000."),
        sources=[SourceRef(document_id="DOC01", file="doc.pdf", page=1, snippet="limit sebesar Rp 17.000.000")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=18_500_000,
        amount_for_limit=18_500_000,
        contract_limit=17_000_000,
    )
    res = verify_checker_rules(**kwargs)
    assert res.verified is True
    assert res.math_ok is True
    assert res.citation_ok is True
    assert res.approval_required is True


def test_T02_invoice_math_error():
    draft = DraftRef(draft_id="D02", draft_type="email", content="Total Rp 8.980.000")
    res = verify_checker_rules(
        draft=draft,
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=None,
        page_texts=PAGE_TEXTS,
        payment_total=8_980_000,
        amount_for_limit=8_980_000,
        contract_limit=10_000_000,
        subtotal=8_000_000,
        tax=880_000
    )
    assert res.math_ok is False
    assert "Aritmetika invoice salah" in res.reasoning


def test_T03_limit_not_found():
    draft = DraftRef(draft_id="D03", draft_type="email", content="Tagihan Rp 12.000.000")
    res = verify_checker_rules(
        draft=draft,
        sources=[],
        code_calculations=None,
        page_texts=PAGE_TEXTS,
        payment_total=12_000_000,
        amount_for_limit=12_000_000,
        contract_limit=None
    )
    assert res.verified is False
    assert res.math_ok is False
    assert res.approval_required is True
    assert "Kontrak tidak ditemukan" in res.reasoning


def test_T04_below_limit():
    calc = CodeCalculations(
        invoice_total=10_000_000,
        contract_limit=12_000_000,
        difference=-2_000_000,
        exceeds_contract=False,
        approval_threshold=10_000_000,
        approval_required=False
    )
    res = verify_checker_rules(
        draft=DraftRef(draft_id="D04", draft_type="email", content="Selisih Rp 2.000.000"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=10_000_000,
        amount_for_limit=10_000_000,
        contract_limit=12_000_000
    )
    assert res.math_ok is True
    assert res.approval_required is False


def test_T05_equal_to_limit():
    calc = CodeCalculations(
        invoice_total=10_000_000,
        contract_limit=10_000_000,
        difference=0,
        exceeds_contract=False,
        approval_threshold=10_000_000,
        approval_required=False
    )
    res = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email", content="Rp 10.000.000"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=10_000_000,
        amount_for_limit=10_000_000,
        contract_limit=10_000_000
    )
    assert res.math_ok is True
    assert res.verified is True


def test_T06_over_by_1():
    calc = CodeCalculations(
        invoice_total=10_000_001,
        contract_limit=10_000_000,
        difference=1,
        exceeds_contract=True,
        approval_threshold=10_000_000,
        approval_required=True
    )
    res = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email", content="Rp 10.000.001"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=10_000_001,
        amount_for_limit=10_000_001,
        contract_limit=10_000_000
    )
    assert res.math_ok is True
    assert res.approval_required is True


def test_T07_citation_errors():
    # Empty snippet
    res = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email", content="Rp 10.000.000"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="")],
        code_calculations=None,
        page_texts=PAGE_TEXTS,
        payment_total=10_000_000,
        amount_for_limit=10_000_000,
        contract_limit=10_000_000
    )
    assert res.citation_ok is False

    # Wrong page
    res = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email", content="Rp 10.000.000"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=3, snippet="limit")],
        code_calculations=None,
        page_texts=PAGE_TEXTS,
        payment_total=10_000_000,
        amount_for_limit=10_000_000,
        contract_limit=10_000_000
    )
    assert res.citation_ok is False


def test_T08_tampered_calculation():
    calc = CodeCalculations(
        invoice_total=10_000_000,
        contract_limit=10_000_000,
        difference=100,
        exceeds_contract=False,
        approval_threshold=10_000_000,
        approval_required=False
    )
    res = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email", content="Rp 10.000.000"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=10_000_000,
        amount_for_limit=10_000_000,
        contract_limit=10_000_000
    )
    assert res.math_ok is False


def test_T09_draft_formats():
    # Valid formats
    calc = CodeCalculations(
        invoice_total=1_500_000,
        contract_limit=10_000_000,
        difference=-8_500_000,
        exceeds_contract=False,
        approval_threshold=10_000_000,
        approval_required=False
    )
    for content in [
        "Rp 1.500.000",
        "Rp1.500.000",
        "IDR 1,500,000",
        "Rp 1.500.000,-",
        "Rp 1.500.000,00",
    ]:
        res = verify_checker_rules(
            draft=DraftRef(draft_id="x", draft_type="email", content=content),
            sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
            code_calculations=calc,
            page_texts=PAGE_TEXTS,
            payment_total=1_500_000,
            amount_for_limit=1_500_000,
            contract_limit=10_000_000
        )
        assert res.verified is True, content

    # Word format fails
    draft_word = DraftRef(draft_id="x", draft_type="email", content="1,5 juta")
    res_word = verify_checker_rules(
        draft=draft_word,
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=None,
        page_texts=PAGE_TEXTS,
        payment_total=1_500_000,
        amount_for_limit=1_500_000,
        contract_limit=10_000_000
    )
    assert res_word.verified is False


def test_T10_amount_for_limit_different():
    # amount_for_limit (e.g. 15jt) vs payment_total (16.5jt incl tax)
    calc = CodeCalculations(
        invoice_total=16_500_000,
        contract_limit=17_000_000,
        difference=-2_000_000,
        exceeds_contract=False,
        approval_threshold=10_000_000,
        approval_required=True
    )
    res = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email", content="Rp 16.500.000 dan Rp 15.000.000"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=16_500_000,
        amount_for_limit=15_000_000,
        contract_limit=17_000_000,
        subtotal=15_000_000,
        tax=1_500_000
    )
    assert res.math_ok is True
    assert res.approval_required is True


def test_T11_invalid_money_types():
    with pytest.raises(ValueError):
        verify_checker_rules(
            draft=DraftRef(draft_id="x", draft_type="email", content="x"),
            sources=[],
            code_calculations=None,
            page_texts={},
            payment_total=-100,
            amount_for_limit=1000,
            contract_limit=1000
        )


# --- T15 sampai T24: new negative tests ---

def _make_base(draft_content, **over):
    kwargs = _valid_kwargs()
    kwargs["draft"] = DraftRef(draft_id="D", draft_type="email", content=draft_content)
    kwargs.update(over)
    return verify_checker_rules(**kwargs)


def test_T15_format_failures_foreign_amount():
    # These foreign number formats must give verified=False because amount not in valid set
    # and reason contains "tidak terverifikasi"
    test_cases = [
        ("Rp. 99.000.000", "case with dot after Rp"),
        ("RP 99.000.000", "uppercase RP"),
        ("rp 99.000.000", "lowercase rp"),
        ("Rp  99.000.000", "double space"),
        ("Rp -99.000.000", "negative with space"),
        ("99.000.000 rupiah", "plain number + word rupiah"),
        ("Rp500.000", "no space between prefix and amount"),
    ]
    for content, desc in test_cases:
        res = _make_base(draft_content=content)
        assert res.verified is False, f"{content}: {desc}, got verified={res.verified}"
        assert res.math_ok is True, f"{content}: math_ok should be True"
        assert res.citation_ok is True, f"{content}: citation_ok should be True"
        assert "tidak terverifikasi" in res.reasoning, f"{content}: reason should contain 'tidak terverifikasi', got: {res.reasoning}"


def test_T16_magnitude_words_whole_word():
    # distribusi dan kontribusi pass
    res = _make_base(draft_content="Distribusi dan kontribusi sesuai Rp 18.500.000")
    assert res.verified is True, f"distribusi/kontribusi should pass, got: {res.verified}, {res.reasoning}"

    # 5jt (attached magnitude) should fail
    res = _make_base(draft_content="Rp 18.500.000 dan 5jt")
    assert res.verified is False, f"5jt should fail, got: {res.verified}, {res.reasoning}"
    assert any("magnitudo" in r or "kata" in r for r in [res.reasoning]) or "tidak terverifikasi" in res.reasoning

    # atribut pass
    res = _make_base(draft_content="Atribut harus tercatat Rp 18.500.000")
    assert res.verified is True, f"atribut should pass, got: {res.verified}, {res.reasoning}"


def test_T17_trailing_punctuation_and_safe_drafts():
    # Rp 1.500.000,00. passes trailing period
    calc = CodeCalculations(
        invoice_total=1_500_000,
        contract_limit=10_000_000,
        difference=-8_500_000,
        exceeds_contract=False,
        approval_threshold=10_000_000,
        approval_required=False
    )
    res = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email", content="Rp 1.500.000,00."),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=1_500_000,
        amount_for_limit=1_500_000,
        contract_limit=10_000_000
    )
    assert res.verified is True, f"trailing . should pass, got: {res.verified}, {res.reasoning}"

    # INV-2027-01 and 01-01-2027 pass
    res = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email",
                       content="Nomor INV-2027-01 tanggal 01-01-2027 Total Rp 18.500.000"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=CodeCalculations(
            invoice_total=18_500_000, contract_limit=17_000_000, difference=1_500_000,
            exceeds_contract=True, approval_threshold=10_000_000, approval_required=True),
        page_texts=PAGE_TEXTS,
        payment_total=18_500_000,
        amount_for_limit=18_500_000,
        contract_limit=17_000_000
    )
    assert res.verified is True, f"safe numbers should pass, got: {res.verified}, {res.reasoning}"


def test_T18_standalone_prefix_fail():
    # Rp alone, IDR alone, Rp with no number after → fail
    for content in ["Rp", "IDR", "Rp "]:
        res = _make_base(draft_content=content)
        assert res.verified is False, f"'{content}' should fail, got: {res.verified}, {res.reasoning}"
        assert "tanpa angka" in res.reasoning or "tidak terverifikasi" in res.reasoning


def test_T19_no_sources():
    res = _make_base(draft_content="Total Rp 18.500.000", sources=[])
    assert res.citation_ok is False
    assert res.verified is False
    assert "Tidak ada sumber" in res.reasoning
    # math_ok should still be True
    assert res.math_ok is True


def test_T20_unknown_document_id():
    res = _make_base(draft_content="Total Rp 18.500.000",
                     sources=[SourceRef(document_id="NOPE_DOC", file="d.pdf", page=1, snippet="limit")])
    assert res.citation_ok is False, f"unknown doc should fail, got: {res.citation_ok}"
    assert "tidak ditemukan" in res.reasoning.lower() or "NOPE" in res.reasoning
    assert res.math_ok is True


def test_T21_input_float_and_bool_raise():
    # float input should raise ValueError
    with pytest.raises(ValueError):
        verify_checker_rules(
            draft=DraftRef(draft_id="x", draft_type="email", content="x"),
            sources=[],
            code_calculations=None,
            page_texts={},
            payment_total=1000.50,  # float
            amount_for_limit=1000,
            contract_limit=1000
        )
    # bool input should raise ValueError
    with pytest.raises(ValueError):
        verify_checker_rules(
            draft=DraftRef(draft_id="x", draft_type="email", content="x"),
            sources=[],
            code_calculations=None,
            page_texts={},
            payment_total=True,  # bool
            amount_for_limit=1000,
            contract_limit=1000
        )


def test_T22_equal_to_limit_counterpart():
    # valid equal-to-limit case: math_ok True
    calc = CodeCalculations(
        invoice_total=10_000_000,
        contract_limit=10_000_000,
        difference=0,
        exceeds_contract=False,
        approval_threshold=10_000_000,
        approval_required=False
    )
    res = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email", content="Rp 10.000.000"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=10_000_000,
        amount_for_limit=10_000_000,
        contract_limit=10_000_000,
    )
    assert res.math_ok is True
    assert res.verified is True

    # tampered difference counterpart: math_ok should be False
    tampered_calc = CodeCalculations(
        invoice_total=10_000_000,
        contract_limit=10_000_000,
        difference=100,   # Wrong: should be 0
        exceeds_contract=False,
        approval_threshold=10_000_000,
        approval_required=False
    )
    res2 = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email", content="Rp 10.000.000"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=tampered_calc,
        page_texts=PAGE_TEXTS,
        payment_total=10_000_000,
        amount_for_limit=10_000_000,
        contract_limit=10_000_000,
    )
    assert res2.math_ok is False, "tampered difference should make math_ok False"
    assert "tidak konsisten" in res2.reasoning


def test_T23_over_by_1_counterpart():
    # valid over-by-1 case: math_ok True, approval_required True
    calc = CodeCalculations(
        invoice_total=10_000_001,
        contract_limit=10_000_000,
        difference=1,
        exceeds_contract=True,
        approval_threshold=10_000_000,
        approval_required=True
    )
    res = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email", content="Rp 10.000.001"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=10_000_001,
        amount_for_limit=10_000_001,
        contract_limit=10_000_000,
    )
    assert res.math_ok is True
    assert res.approval_required is True

    # tampered approval_required counterpart: math_ok False, but approval_required True in output
    tampered_calc = CodeCalculations(
        invoice_total=10_000_001,
        contract_limit=10_000_000,
        difference=1,
        exceeds_contract=True,
        approval_threshold=10_000_000,
        approval_required=False   # Wrong: should be True
    )
    res2 = verify_checker_rules(
        draft=DraftRef(draft_id="x", draft_type="email", content="Rp 10.000.001"),
        sources=[SourceRef(document_id="DOC01", file="d.pdf", page=1, snippet="limit")],
        code_calculations=tampered_calc,
        page_texts=PAGE_TEXTS,
        payment_total=10_000_001,
        amount_for_limit=10_000_001,
        contract_limit=10_000_000,
    )
    assert res2.math_ok is False, "tampered approval_required should make math_ok False"
    assert res2.approval_required is True, "output approval_required must always be computed from payment_total, not from code_calculations"


def test_T24_safe_draft_texts_pass():
    """Otherwise valid I01 case; these texts must not trigger false positives."""
    calc = CodeCalculations(
        invoice_total=18_500_000,
        contract_limit=17_000_000,
        difference=1_500_000,
        exceeds_contract=True,
        approval_threshold=10_000_000,
        approval_required=True,
    )
    base = dict(
        sources=[SourceRef(document_id="DOC01", file="doc.pdf", page=1, snippet="limit sebesar Rp 17.000.000")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=18_500_000,
        amount_for_limit=18_500_000,
        contract_limit=17_000_000,
    )
    for content in [
        "Jatuh tempo 31 Desember 2026. Total Rp 18.500.000.",
        "Invoice INV-001 sebesar Rp 18.500.000.",
        "Sesuai Pasal 4, dibalas dalam 7 hari, PPN 11%. Total Rp 18.500.000.",
        "Total Rp 18.500.000, 30 hari.",
    ]:
        res = verify_checker_rules(
            draft=DraftRef(draft_id="D", draft_type="email", content=content),
            **base,
        )
        assert res.verified is True, f"{content!r} should pass: {res.reasoning}"
        assert res.math_ok is True
        assert res.citation_ok is True


def test_T25_must_fail_ambiguous_amounts():
    """Otherwise valid I01 case; ambiguous/unprefixed amounts must fail closed."""
    calc = CodeCalculations(
        invoice_total=18_500_000,
        contract_limit=17_000_000,
        difference=1_500_000,
        exceeds_contract=True,
        approval_threshold=10_000_000,
        approval_required=True,
    )
    base = dict(
        sources=[SourceRef(document_id="DOC01", file="doc.pdf", page=1, snippet="limit sebesar Rp 17.000.000")],
        code_calculations=calc,
        page_texts=PAGE_TEXTS,
        payment_total=18_500_000,
        amount_for_limit=18_500_000,
        contract_limit=17_000_000,
    )
    cases = [
        ("Tagihan 99.000.000, 3 hari lagi", "tidak terverifikasi"),
        ("Bayar 99.000.000 2027", "tidak terverifikasi"),
        ("puluhan jutaan Rp 18.500.000", "Format angka tidak terbaca"),
    ]
    for content, reason_part in cases:
        res = verify_checker_rules(
            draft=DraftRef(draft_id="D", draft_type="email", content=content),
            **base,
        )
        assert res.verified is False, f"{content!r} should fail"
        assert res.math_ok is True, f"{content!r} math_ok should stay True"
        assert res.citation_ok is True, f"{content!r} citation_ok should stay True"
        assert reason_part in res.reasoning, f"{content!r} reason: {res.reasoning}"
