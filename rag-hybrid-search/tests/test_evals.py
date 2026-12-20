from app.evals import answer_relevance, context_precision, faithfulness


def test_faithfulness_supported_answer_scores_high():
    score = faithfulness(
        "Employees get 24 days of annual leave. [leave-policy.md#0]",
        ["Every employee gets 24 days of paid annual leave per year."],
    )
    assert score > 0.8


def test_faithfulness_hallucinated_answer_scores_low():
    score = faithfulness(
        "Employees get a free company car and unlimited holidays.",
        ["Every employee gets 24 days of paid annual leave per year."],
    )
    assert score < 0.4


def test_context_precision():
    assert context_precision(["a.md", "a.md", "b.md"], "a.md") == 2 / 3
    assert context_precision([], "a.md") == 0.0


def test_answer_relevance_keywords():
    good = answer_relevance("How many leave days?",
                            "Employees get 24 days of annual leave.",
                            ["24", "annual leave"])
    bad = answer_relevance("How many leave days?",
                           "The cafeteria serves lunch at noon.",
                           ["24", "annual leave"])
    assert good > bad


def test_evals_endpoint_reasonable_scores(client):
    body = client.get("/evals").json()
    assert body["sample_size"] == 10
    avg = body["averages"]
    # Extractive answers are verbatim from context: faithfulness ~1.
    assert avg["faithfulness"] >= 0.9
    assert avg["context_precision"] >= 0.5
    assert avg["answer_relevance"] >= 0.8
    for row in body["results"]:
        assert row["retrieved_sources"], row["question"]
        # Expected document should be the top hit for sample questions.
        assert row["retrieved_sources"][0] == row["expected_source"], row
