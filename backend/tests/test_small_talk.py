"""C45: greetings get an answer first; the usual is one short line, never the whole reply."""

import pytest

from app.genie.small_talk import friendly, is_small_talk

PITCH = "Your usual from Cafe 1: 2 x Dosa (₹300)? Shall I add it to your cart?"


@pytest.mark.parametrize("message", [
    "hi how are you doing", "hi", "Hello Genie!", "hey, what's up?", "good morning", "how are you?",
    "kaise ho bhai", "namaste", "thanks!", "thank you so much", "bye", "hii how r u", "नमस्ते",
    "आप कैसे हैं",
])  # fmt: skip
def test_small_talk(message):
    assert is_small_talk(message)


@pytest.mark.parametrize("message", [
    "hi, a dosa please", "hey show me biryani", "how is the dosa?", "I'm hungry", "ok thanks",
    "yes", "my usual please", "hi I'm allergic to milk", "what should I get?", "",
])  # fmt: skip
def test_not_small_talk(message):
    assert not is_small_talk(message)


def test_the_reported_message_gets_an_answer_first():
    reply = friendly(PITCH, "hi how are you doing", "Cafe 1", False)
    assert reply.startswith("I'm doing great, thanks for asking!")
    assert reply.endswith("Your usual from Cafe 1 is there too, if you fancy it.")
    assert "cart" not in reply and "₹300" not in reply


def test_the_models_own_answer_is_kept_without_the_pitch():
    reply = friendly(f"I'm doing well, thank you! {PITCH}", "how are you?", None, False)
    assert reply == "I'm doing well, thank you!"
    good = "Hello! What are you in the mood for?"
    assert friendly(good, "hi", None, False) == good


def test_a_reply_that_skips_the_question_gets_an_answer_in_front():
    reply = friendly("What would you like to eat?", "how are you?", None, False)
    assert reply == "I'm doing great, thanks for asking! What would you like to eat?"


def test_hinglish_and_thanks():
    assert friendly(PITCH, "kaise ho", "Cafe 1", False).startswith("Main badhiya hoon")
    assert friendly(PITCH, "thanks!", "Cafe 1", False).startswith("You're welcome!")
    assert "usual" not in friendly(PITCH, "thanks!", "Cafe 1", False)


def test_hungry_without_a_dish_may_mention_the_usual_but_not_the_cart():
    reply = friendly(PITCH, "I'm hungry", "Cafe 1", False)
    assert "Your usual from Cafe 1" in reply and "cart" not in reply
    assert reply.endswith("Or tell me what you feel like eating.")


def test_a_request_for_the_usual_is_left_alone():
    assert friendly(PITCH, "my usual please", "Cafe 1", True) == PITCH
