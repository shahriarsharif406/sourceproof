from app.match import ACCEPT, CANDIDATE_MIN, match_score, norm

CAND = {"title": "Global warming and recurrent mass bleaching of corals", "year": 2017, "authors": ["Hughes", "Kerry"]}


def test_exact_title_year_author_is_high():
    assert match_score(CAND, CAND["title"], ["Hughes"], 2017) >= 0.95


def test_wrong_year_by_3_is_listed_but_rejected():
    s = match_score(CAND, CAND["title"], [], 2020)  # no author given -> 0.5 weight
    assert CANDIDATE_MIN <= s < ACCEPT
    s2 = match_score(CAND, CAND["title"], ["Nobody"], 2020)
    assert CANDIDATE_MIN <= s2 < ACCEPT


def test_unrelated_is_low():
    assert match_score(CAND, "Neural machine translation with attention", ["Bahdanau"], 2014) < CANDIDATE_MIN


def test_no_title_uses_partial_ratio_on_ref_raw():
    ref = "Hughes, T. (2017). Global warming and recurrent mass bleaching of corals. Nature."
    assert match_score(CAND, None, ["Hughes"], 2017, ref) >= ACCEPT


def test_norm_strips_diacritics_and_punct():
    assert norm("Müller,  Zhāng: A-B!") == "muller zhang a b"


def test_subset_title_by_other_author_is_not_accepted():
    from app.match import ACCEPT, match_score
    cand = {"title": "Denoising Diffusion Probabilistic Models for Missing Methylation Data",
            "authors": ["Smith", "Lee"], "year": 2024}
    assert match_score(cand, "Denoising Diffusion Probabilistic Models", ["Ho", "Jain", "Abbeel"], 2020, "") < ACCEPT


def test_exact_title_still_accepted():
    from app.match import ACCEPT, match_score
    cand = {"title": "Attention Is All You Need", "authors": ["Vaswani", "Shazeer"], "year": 2017}
    assert match_score(cand, "Attention is all you need", ["Vaswani"], 2017, "") >= ACCEPT


def test_same_title_different_first_author_is_only_a_candidate():
    from app.match import ACCEPT, CANDIDATE_MIN, match_score
    cand = {"title": "Denoising Diffusion Probabilistic Models", "authors": ["Smith", "Lee"], "year": 2021}
    s = match_score(cand, "Denoising Diffusion Probabilistic Models", ["Ho", "Jain", "Abbeel"], 2020, "")
    assert CANDIDATE_MIN <= s < ACCEPT


def test_abstract_from_another_paper_is_rejected():
    from app.pipeline import abstract_plausible
    assert not abstract_plausible("In this study we used a generative AI model to address missing methylation data in leukemia samples.",
                                  "Denoising Diffusion Probabilistic Models")
    assert abstract_plausible("We present high quality image synthesis using diffusion probabilistic models, a class of latent variable models.",
                              "Denoising Diffusion Probabilistic Models")
