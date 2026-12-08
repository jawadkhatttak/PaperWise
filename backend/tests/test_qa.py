"""Answering: citations come from stored records and other knowledge is labelled."""
import json

import pytest

from app.services.arithmetic import calculation_problems
from app.services.llm import LLMRouter
from app.services.qa import AnswerService, plain_maths, verify_citations

from .conftest import FakeProvider

QUESTION = "What is molarity of a solution?"
OFF_TOPIC = "Who invented the telephone in history?"


def ask(db, library, provider=None, question=QUESTION, **options):
    router = LLMRouter([provider] if provider else [])
    return AnswerService(library, router).answer(db, question, 9, **options)


def reply(answer, sufficient=True):
    return json.dumps({"sufficient": sufficient, "answer": answer})


def test_invented_citations_and_page_numbers_are_removed():
    text, used, removed = verify_citations("Fact [S1][S9]. More [S2, S7] (see page 412). [E1]", {"S1", "S2"})
    assert used == ["S1", "S2"] and removed == 3
    assert "S9" not in text and "412" not in text and "[S2]" in text


def test_wide_bracket_citations_are_understood():
    text, used, removed = verify_citations("One【S1】. Two【S2†L3-L9】. Three【S9】.", {"S1", "S2"})
    assert (text, used, removed) == ("One[S1]. Two[S2]. Three.", ["S1", "S2"], 1)


@pytest.mark.parametrize("raw,plain", [
    (r"so \(n = 26 \div 5.25 \approx 5\).", "so n = 26 ÷ 5.25 ≈ 5."),
    (r"\[M = \frac{\text{moles}}{\text{volume in dm}^3}\]", "M = moles / (volume in dm^3)"),
    (r"$$F = m \times a$$", "F = m × a"),
    (r"R = \frac{V}{I} = 5\,\Omega", "R = V / I = 5 Ω"),
    ("Costs Rs 5 [S1]. A normal (bracket).", "Costs Rs 5 [S1]. A normal (bracket)."),
    ("$E = F / q$, where $F$ is the force [S1].", "E = F / q, where F is the force [S1]."),
    ("It costs $5 today and $10 tomorrow.", "It costs $5 today and $10 tomorrow."),
])
def test_latex_is_shown_as_plain_maths(raw, plain):
    assert plain_maths(raw) == plain


def test_answer_cites_real_pages_only(seeded, library):
    provider = FakeProvider(reply("Molarity is moles of solute per dm3 [S1] [S42] (page 999)."))
    response = ask(seeded, library, provider)
    assert response.status == "answered" and response.mode == "ai"
    citation = response.citations[0]
    assert citation["ref"] == "S1" and citation["book_title"] == "Test Chemistry IX"
    assert citation["chapter_number"] == 6 and 3 <= citation["page_start"] <= 5
    assert "999" not in response.answer and "S42" not in response.answer
    assert any("removed" in n for n in response.notices)
    system, prompt = provider.calls[0]
    assert "[S1]" in prompt and "Molarity" in prompt and "exam" in system.lower()


def test_exercise_passages_are_never_used_as_evidence(seeded, library):
    response = ask(seeded, library, question="Which one is a homogeneous mixture smoke air fog smog?")
    shown = response.citations + response.other_passages
    assert shown and all("Choose the correct option" not in c["excerpt"] for c in shown)


def test_uncited_exam_answer_is_replaced_by_a_labelled_one(seeded, library):
    provider = FakeProvider(reply("Molarity is something I remember."))
    response = ask(seeded, library, provider)
    assert (response.status, response.mode) == ("answered", "ai_tutor") and response.citations == []
    assert any("isn't exactly in your textbook" in n for n in response.notices)
    assert "Use ONLY" in provider.calls[0][0] and "Use ONLY" not in provider.calls[1][0]


def test_without_a_provider_textbook_passages_are_shown_and_labelled(seeded, library):
    response = ask(seeded, library)
    assert (response.status, response.mode) == ("extract", "textbook_extract")
    assert response.citations and "[S1]" in response.answer
    assert any("No AI provider" in n for n in response.notices)


def test_question_the_book_cannot_answer_is_answered_by_ai_with_the_pages_found(seeded, library):
    def answer(system, prompt):
        return reply("", sufficient=False) if "Use ONLY" in system else reply("About 5.27 years.")

    response = ask(seeded, library, FakeProvider(answer))
    assert (response.status, response.mode, response.answer) == ("answered", "ai_tutor", "About 5.27 years.")
    assert response.notices[0].startswith("This isn't exactly in your textbook, but here is the answer.")
    assert response.other_passages, "pages that were found are still shown"


def test_question_outside_the_book_goes_straight_to_a_labelled_answer(seeded, library):
    provider = FakeProvider(reply("Bell patented it in 1876 [S1]."))
    response = ask(seeded, library, provider, question=OFF_TOPIC)
    assert (response.status, response.mode) == ("answered", "ai_tutor")
    assert len(provider.calls) == 1 and "S1" not in response.answer and response.other_passages == []
    assert "isn't exactly in your textbook" in response.notices[0]


def test_non_study_question_is_refused(seeded, library):
    response = ask(seeded, library, FakeProvider(reply("", sufficient=False)), question=OFF_TOPIC)
    assert response.status == "insufficient" and "school study" in response.notices[0]


def test_off_topic_question_without_ai_is_declined(seeded, library):
    response = ask(seeded, library, question=OFF_TOPIC)
    assert response.status == "insufficient" and response.answer == ""


def test_failed_ai_falls_back_to_the_textbook(seeded, library):
    response = ask(seeded, library, FakeProvider("not json"))
    assert (response.status, response.mode) == ("extract", "textbook_extract")
    assert any("could not be read" in n for n in response.notices)


def test_answer_lists_close_past_paper_questions_including_mcqs(seeded, library):
    response = ask(seeded, library, question="Ink spreads in water because of diffusion")
    kinds = {q["type"] for q in response.past_questions}
    assert "mcq" in kinds and len(response.past_questions) <= 6
    assert all("answer_key" not in q for q in response.past_questions)
    assert response.past_questions[0]["text"].startswith("Ink spreads")


def test_other_class_is_suggested_only_when_it_covers_the_question(seeded, library):
    assert ask(seeded, library).other_class is None
    from_ten = AnswerService(library, LLMRouter([])).answer(seeded, QUESTION, 10)
    assert from_ten.other_class == {"class_level": 9, "chapter_number": 6, "chapter_title": "Solutions"}


def test_wrong_calculation_in_an_answer_is_pointed_out(seeded, library):
    response = ask(seeded, library, FakeProvider(reply("E = 0.600 N / 30 C = 2 × 10 N/C [S1].")))
    assert any("does not add up" in n for n in response.notices)


@pytest.mark.parametrize("text", [
    "E = 0.600 N / 30 C = 2 × 10 N/C", "speed = 100 m / 20 s = 8 m/s", "F = 5 × 4 = 25 N",
])
def test_calculations_that_do_not_add_up_are_found(text):
    assert calculation_problems(text)


@pytest.mark.parametrize("text", [
    "E = 0.600 N / 30 µC = 2.00 × 10^4 N/C", "n = 26 ÷ 5.25 ≈ 5", "efficiency = 80 / 320 × 100 = 25%",
    "moles = 1.6 g / 40 g = 0.04 mol", "V = 300 × 283 / 290 = 292.8 ml", "R = 3.0 V / 2.0 A = 1.5 Ω",
    "E = 3 × 10^8 / 1.5 = 2 × 10^8 m/s", "density = 500 g / 2 cm = 250", "M = 0.5 mol / 1.5 dm³ = 0.333 M",
    "v = 6 × 2 × 0.04 = 0.48 N", "1/2 of 10 is 5",
])
def test_correct_or_unreadable_calculations_are_left_alone(text):
    assert calculation_problems(text) == []


def follow_up(db, library, provider, *messages):
    turns = [{"role": "user" if i % 2 == 0 else "assistant", "content": text} for i, text in enumerate(messages)]
    return AnswerService(library, LLMRouter([provider] if provider else [])).follow_up(db, turns, 9)


def test_follow_up_sees_the_conversation_and_keeps_the_topic(seeded, library):
    provider = FakeProvider(reply("Think of salt in a glass of water [S1] [S9]."))
    response = follow_up(seeded, library, provider, QUESTION, "Molarity is moles per dm3 [S4].",
                         "I still don't understand, explain it more simply")
    assert (response.status, response.mode) == ("answered", "ai_tutor")
    assert [c["ref"] for c in response.citations] == ["S1"] and "S9" not in response.answer
    system, prompt = provider.calls[0]
    assert "continuing a conversation" in system
    assert "Student: What is molarity" in prompt and "Tutor: Molarity is moles per dm3 ." in prompt
    assert "newest message: I still don't understand" in prompt and "Textbook passages" in prompt


def test_follow_up_without_ai_explains_what_is_needed(seeded, library):
    response = follow_up(seeded, library, None, QUESTION, "An answer.", "Why?")
    assert response.status == "insufficient" and "AI key" in response.notices[0]


def test_follow_up_refuses_non_study_requests(seeded, library):
    response = follow_up(seeded, library, FakeProvider(reply("", sufficient=False)), QUESTION, "An answer.",
                         "Tell me a joke about my teacher")
    assert response.status == "insufficient" and "school study" in response.notices[0]


def test_numerical_question_includes_a_deterministic_calculation(seeded, library):
    response = ask(seeded, library, question="Calculate the molarity of a solution containing 2 moles of NaOH in 4 dm3.")
    assert response.calculation[0]["answers"][0]["value"] == 0.5


def test_matching_official_marking_scheme_is_shown(seeded, library):
    response = ask(seeded, library, question="Explain molarity with the help of formulae.")
    assert response.marking_scheme and response.marking_scheme["year"] == 2023
    assert len(response.marking_scheme["points"]) == 3


# --- Phase 1 follow-up: faults found by grading real answers -----------------------------------------

def test_a_cited_sentence_the_page_does_not_say_is_flagged():
    from app.services.qa import unsupported_sentences

    citations = [{"ref": "S1", "excerpt": "Diffusion is the spreading of particles of one substance into another substance."}]
    answer = (
        "Diffusion is the spreading of particles of one substance into another substance [S1].\n"
        "Lanthanides and actinides are hard metals that float on water like sodium [S1]."
    )
    assert unsupported_sentences(answer, citations) == ["Lanthanides and actinides are hard metals that float on water like sodium."]


def test_short_or_uncited_sentences_are_not_flagged():
    from app.services.qa import unsupported_sentences

    citations = [{"ref": "S1", "excerpt": "Molarity is moles of solute per dm3 of solution."}]
    assert unsupported_sentences("Remember this for the exam. Yes [S1].", citations) == []


def test_the_textbook_only_answer_warns_about_a_sentence_beyond_the_page(seeded, library):
    from app.services.qa import AnswerService
    from app.services.llm import LLMRouter

    reply = json.dumps({"sufficient": True, "answer": (
        "Molarity is the number of moles of solute dissolved in one dm3 of solution [S1].\n"
        "Noble gases always form crystalline solids that conduct electricity at room temperature [S1].")})
    service = AnswerService(library, LLMRouter([FakeProvider(reply)]))
    response = service.answer(seeded, "What is molarity?", 9, "chemistry")
    assert any("Check this against the cited page" in n and "Noble gases" in n for n in response.notices)


def test_daniell_and_daniel_are_the_same_word():
    from app.services.text import tokens

    assert tokens("Daniell cell") == tokens("Daniel cell")
