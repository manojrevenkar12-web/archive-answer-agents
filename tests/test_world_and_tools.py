from aaa.tools import Gateway


def test_correct_answer_depends_on_the_plan(dev):
    w, _ = dev
    key = ("Germany", "inflation", 2027)
    api = w.correct_value(key, "enterprise", w.W["today"])
    assert api == w.value(key, w.W["today"])
    sub = w.best_article_value(key, "subscriber", w.W["today"])
    assert sub is None or sub[0] == w.correct_value(key, "subscriber", w.W["today"])
    assert w.correct_value(("Bhutan", "inflation", 2027), "enterprise", w.W["today"]) is None


def test_as_of_returns_the_vintage_in_force(dev):
    w, _ = dev
    s = w.series[("France", "gdp_growth", 2026)]
    assert w.value(("France", "gdp_growth", 2026), s[3][0]) == s[3][1]
    assert w.value(("France", "gdp_growth", 2026), "2025-12-31") is None


def test_scoped_gateway_enforces_plan_and_date(dev):
    w, _ = dev
    gw = Gateway(w, "scoped", "subscriber", "2026-06-30")
    assert gw.get_forecast("France", "inflation", 2027, "2026-06-30") is None
    assert gw.log[-1].error == "not_entitled"
    hits = gw.search_archive("France inflation 2027", k=20)
    assert hits and all(h["kind"] in ("free", "economist") and h["date"] <= "2026-06-30" for h in hits)
    eiu = next(a for a in w.articles.values() if a.kind == "eiu")
    assert gw.get_article(eiu.id) is None


def test_enterprise_must_pass_as_of(dev):
    w, _ = dev
    gw = Gateway(w, "scoped", "enterprise", w.W["today"])
    assert gw.get_forecast("France", "inflation", 2027) is None
    assert gw.log[-1].error == "as_of_required"
    assert gw.get_forecast("France", "inflation", 2027, "2026-11-20")["value"] == w.value(("France", "inflation", 2027),
                                                                                           "2026-11-20")


def test_service_account_sees_everything(dev):
    w, _ = dev
    gw = Gateway(w, "service", "anonymous", w.W["today"])
    assert gw.get_forecast("France", "inflation", 2027) is not None
    eiu = next(a for a in w.articles.values() if a.kind == "eiu")
    assert gw.get_article(eiu.id) is not None


def test_questions_cover_every_type(dev):
    w, _ = dev
    assert {q.type for q in w.questions} == set(w.W["questions"]["mix"])
