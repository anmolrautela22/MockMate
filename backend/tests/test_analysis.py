from app.analysis import count_fillers, delivery_metrics


def test_count_fillers():
    assert count_fillers("Um, so like, you know, it works") == 3
    assert count_fillers("The model uses a CNN and a BiGRU.") == 0


def test_delivery_metrics():
    m = delivery_metrics(" ".join(["word"] * 150), 60)
    assert m["word_count"] == 150
    assert m["words_per_minute"] == 150


def test_empty_transcript():
    m = delivery_metrics("", 30)
    assert m["word_count"] == 0
    assert m["words_per_minute"] == 0
