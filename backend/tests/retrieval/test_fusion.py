import pytest

from app.retrieval.fusion import reciprocal_rank_fusion


def test_a_chunk_both_searches_found_beats_each_lists_number_one():
    semantic = ["A", "B", "C"]
    keyword = ["D", "A", "E"]

    fused = reciprocal_rank_fusion([semantic, keyword])

    assert [item for item, _ in fused] == ["A", "D", "B", "C", "E"]


def test_score_adds_one_over_k_plus_rank_from_each_list():
    fused = dict(reciprocal_rank_fusion([["A", "B"], ["B"]], k=60))

    assert fused["A"] == pytest.approx(1 / 61)
    assert fused["B"] == pytest.approx(1 / 62 + 1 / 61)


def test_equal_scores_keep_the_order_they_were_first_seen():
    fused = reciprocal_rank_fusion([["A"], ["B"]])

    assert [item for item, _ in fused] == ["A", "B"]


def test_empty_rankings_give_nothing():
    assert reciprocal_rank_fusion([[], []]) == []
