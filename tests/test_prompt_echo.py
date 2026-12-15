import unittest

from kasa_sr.speech.assistant_commands import interpret_request, without_prompt_echo

ASK = "Yes. How may I help you?"
RETRY = "I didn't catch the request. Try a short command like, what time is it. I'm listening."


class TestPromptEcho(unittest.TestCase):
    def test_prompt_heard_before_the_request_is_removed(self):
        for heard, request in (("How may I help you what time is it", "what time is it"),
                               ("Yes how may I help you open notepad", "open notepad"),
                               ("may I help you. type hello how are you", "type hello how are you"),
                               ("is it I'm listening open my documents", "open my documents")):
            prompt = RETRY if "listening" in heard else ASK
            self.assertEqual(without_prompt_echo(heard, prompt), request)
        self.assertEqual(interpret_request(without_prompt_echo("help you what time is it", ASK)), "time")

    def test_the_users_own_words_are_kept(self):
        for heard in ("what time is it", "is it raining", "what time is it please", "how are you doing",
                      "you open notepad", "open"):
            self.assertEqual(without_prompt_echo(heard, RETRY), heard)
            self.assertEqual(without_prompt_echo(heard, ASK), heard)
