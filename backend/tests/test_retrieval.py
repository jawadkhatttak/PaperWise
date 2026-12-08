"""Embeddings, hybrid retrieval and question matching."""
import numpy as np
import pytest

from app.services.question_search import relation
from app.services.retrieval import Document, HybridIndex
from app.services.text import entities, tokens

DOCS = [
    Document(1, "Diffusion is the mixing of particles because of random motion.", {"class": 9}),
    Document(2, "Molarity is the number of moles of solute in one dm3 of solution.", {"class": 9}),
    Document(3, "A Daniell cell converts chemical energy into electrical energy.", {"class": 9}),
    Document(4, "Molarity of acids is used in titration.", {"class": 10}),
]


def test_hybrid_search_ranks_and_filters(embedder):
    index = HybridIndex(DOCS, embedder)
    hits = index.search("define molarity", k=3, where=lambda meta: meta["class"] == 9)
    assert hits[0].id == 2 and hits[0].keyword == 1.0
    assert 4 not in [h.id for h in hits], "class filter applies before ranking"
    assert index.search("molarity", where=lambda meta: False) == []
    assert index.search("   ") == []
    assert HybridIndex([], embedder).search("anything") == []


def test_keyword_only_mode_ignores_unrelated_documents(embedder):
    hits = HybridIndex(DOCS, embedder).search("Daniell cell", mode="keyword", k=4)
    assert [h.id for h in hits] == [3]


def test_index_is_persisted_and_rebuilt_only_when_text_changes(embedder, tmp_path):
    calls = []
    original = embedder.encode
    embedder.encode = lambda texts: (calls.append(len(texts)), original(texts))[1]
    HybridIndex(DOCS, embedder, tmp_path / "ünïcode", "t")
    HybridIndex(DOCS, embedder, tmp_path / "ünïcode", "t")
    assert calls == [4]
    HybridIndex(DOCS[:-1], embedder, tmp_path / "ünïcode", "t")
    assert calls == [4, 3]


def test_tokens_and_entities():
    assert tokens("What are the solutions of H₂SO₄?") == ["solution", "h2so4"]
    assert entities("pH of 0.5 M HCl") == {"0.5", "HCl"}
    assert entities("Mass of 2.50 g NaOH") == {"2.5", "NaOH"}


@pytest.mark.parametrize("a,b,similarity,expected", [
    ("Why NaOH is a strong but NH4OH is a weak electrolyte?", "Why NaOH is strong but NH4OH is weak electrolyte?", 0.99, "repeated"),
    ("Calculate the pH of 0.5 M HCl.", "Calculate the pH of 0.079 M HCl.", 0.97, "similar"),
    ("Differentiate between diffusion and effusion.", "Differentiate between glucose and fructose.", 0.76, "related"),
    ("Define electroplating.", "What are the raw materials for sodium carbonate?", 0.5, None),
])
def test_repeated_similar_related(a, b, similarity, expected):
    assert relation(a, b, similarity) == expected


@pytest.mark.models
def test_embeddings_are_normalised_and_meaningful():
    from app.services.embeddings import get_embedder

    model = get_embedder()
    vectors = model.encode(["Evaporation causes cooling.", "A liquid becomes cooler when it evaporates.", "The periodic table has groups."])
    assert vectors.shape == (3, 384)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    assert vectors[0] @ vectors[1] > vectors[0] @ vectors[2] + 0.1
    assert model.encode([]).shape == (0, 384)
    assert model.encode_query("why does evaporation cool").shape == (384,)
