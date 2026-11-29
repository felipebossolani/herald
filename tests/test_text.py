from herald.text.match import find_terms, fold, jaccard, shingles
from herald.text.urls import canonical_url, url_id
from herald.text.wire import detect_wire, is_wire_origin


def test_Should_StripTrackingParamsAndWww_When_Canonicalizing():
    a = canonical_url("http://www.Valor.globo.com/x/y/?utm_source=tw&id=3&gclid=abc#top")
    assert a == "https://valor.globo.com/x/y?id=3"


def test_Should_TreatAmpVariantAsSameArticle_When_Canonicalizing():
    assert url_id("https://amp.example.com/news/a/amp/") == url_id("https://example.com/news/a")


def test_Should_MatchAccentInsensitiveWholeWords_When_FindingTerms():
    assert find_terms("Câmara aprova reforma tributária", ["camara", "Reforma Tributaria"]) == [
        "camara",
        "Reforma Tributaria",
    ]
    assert find_terms("Pixar lança filme", ["Pix"]) == []


def test_Should_SupportRegexTerms_When_PrefixedWithRe():
    assert find_terms("BBB26 começa", ["re:BBB2\\d"]) == ["re:BBB2\\d"]


def test_Should_FoldAccentsAndCase():
    assert fold("Ação ÍNDICE") == "acao indice"


def test_Should_ScoreSimilarTitlesHigher_When_ComparingShingles():
    a = shingles("Copom mantém Selic em 15% ao ano")
    b = shingles("Copom mantém a Selic em 15% pela quarta vez")
    c = shingles("Apple lança novo iPhone")
    assert jaccard(a, b) > jaccard(a, c)


def test_Should_DetectWireCredit_When_LedeCreditsAgency():
    assert detect_wire("https://site.com/a", None, "Texto da notícia. (Estadão Conteúdo)") == (
        "estadao-conteudo"
    )
    assert detect_wire("https://site.com/a", None, "Com informações da Reuters.") == "reuters"
    assert detect_wire("https://site.com/a", "Folhapress", "") == "folhapress"


def test_Should_DetectApDateline():
    assert detect_wire("https://site.com/a", None, "WASHINGTON (AP) — The Senate voted") == "ap"


def test_Should_NotTagBloombergLinea_When_DetectingWire():
    assert detect_wire("https://bloomberglinea.com.br/a", None, "Por Bloomberg Línea") is None


def test_Should_RecognizeWireOrigin_When_UrlIsAgencyDomain():
    url = "https://agenciabrasil.ebc.com.br/economia/noticia/x"
    assert detect_wire(url, None, "") == "agencia-brasil"
    assert is_wire_origin(url, "agencia-brasil")
    assert not is_wire_origin("https://g1.globo.com/x", "agencia-brasil")
