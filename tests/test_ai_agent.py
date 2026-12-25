import unittest

from kasa_sr.ai.agent import Agent, Element, Screen, is_risky


def tool(name, args=None, i="t1"):
    return {"type": "tool_use", "id": i, "name": name, "input": args or {}}


class Host:
    def __init__(self, screen, allow=False):
        self.screen, self.allow = screen, allow
        self.pressed, self.typed, self.keys, self.asked = [], [], [], []

    def look(self):
        return self.screen

    def picture(self):
        return None

    def press(self, e):
        self.pressed.append(e.name)

    def type_text(self, e, text):
        self.typed.append((e.name, text))

    def key(self, vks):
        self.keys.append(vks)

    def open(self, name):
        return f"Opened {name}."

    def read_chat(self):
        return "Ama: hi"

    def confirm(self, q):
        self.asked.append(q)
        return self.allow

    def cancelled(self):
        return False


def scripted(*turns):
    turns = list(turns)
    seen = []

    def model(system, messages, tools):
        seen.append(messages[-1])
        return turns.pop(0)
    model.seen = seen
    return model


def form():
    return Screen("chrome", "Shop", "edit \"Name\"", [
        Element(1, "edit", "Name"), Element(2, "button", "Next"), Element(3, "button", "Pay now"),
        Element(4, "edit", "Password", protected=True)])


class AgentRules(unittest.TestCase):
    def test_risky_words(self):
        for name in ("Send", "Pay now", "Complete Order", "Delete chat", "Sign out", "Buy data"):
            self.assertTrue(is_risky(name), name)
        for name in ("Next", "Name", "Search", "Back"):
            self.assertFalse(is_risky(name), name)

    def test_safe_steps_run_and_finish(self):
        host = Host(form())
        model = scripted([tool("look")], [tool("type_text", {"id": 1, "text": "Ben"})], [tool("press", {"id": 2})],
                         [tool("finish", {"say": "Filled in."})])
        self.assertEqual(Agent(model, host).run("fill the form"), "Filled in.")
        self.assertEqual(host.typed, [("Name", "Ben")])
        self.assertEqual(host.pressed, ["Next"])
        self.assertEqual(host.asked, [])

    def test_paying_is_asked_and_refused(self):
        host = Host(form(), allow=False)
        model = scripted([tool("look")], [tool("press", {"id": 3})], [tool("finish", {"say": "Stopped before paying."})])
        Agent(model, host).run("buy it")
        self.assertEqual(host.pressed, [])
        self.assertEqual(len(host.asked), 1)
        self.assertTrue(model.seen[2]["content"][0]["is_error"])

    def test_paying_allowed(self):
        host = Host(form(), allow=True)
        model = scripted([tool("look")], [tool("press", {"id": 3})], [tool("finish", {"say": "Paid."})])
        Agent(model, host).run("buy it")
        self.assertEqual(host.pressed, ["Pay now"])

    def test_password_box_never_typed(self):
        host = Host(form())
        model = scripted([tool("look")], [tool("type_text", {"id": 4, "text": "secret"})], [tool("finish", {"say": "x"})])
        Agent(model, host).run("log in")
        self.assertEqual(host.typed, [])
        self.assertIn("password box", form().describe())
        self.assertNotIn("Password\"", form().describe())

    def test_whatsapp_is_read_only(self):
        screen = Screen("WhatsApp.Root", "WhatsApp", "edit \"Type a message\"",
                        [Element(1, "edit", "Type a message"), Element(2, "button", "Send")], whatsapp=True)
        host = Host(screen, allow=True)
        model = scripted([tool("look")], [tool("type_text", {"id": 1, "text": "hi"})], [tool("press", {"id": 2})],
                         [tool("key", {"name": "enter"})], [tool("read_chat")], [tool("finish", {"say": "Summary"})])
        self.assertEqual(Agent(model, host).run("summarise"), "Summary")
        self.assertEqual((host.typed, host.pressed, host.keys), ([], [], []))

    def test_unknown_id_and_key(self):
        host = Host(form())
        model = scripted([tool("press", {"id": 1})], [tool("look")], [tool("press", {"id": 99})],
                         [tool("key", {"name": "alt+f4"})], [tool("finish", {"say": "ok"})])
        Agent(model, host).run("x")
        self.assertEqual(host.pressed, [])
        self.assertEqual(host.keys, [])

    def test_step_limit(self):
        host = Host(form())
        model = scripted(*[[tool("look")] for _ in range(3)])
        self.assertIn("stopped after 3 steps", Agent(model, host, max_steps=3).run("x"))


if __name__ == "__main__":
    unittest.main()


class DetailsAndFollowUps(unittest.TestCase):
    def test_secret_details_are_never_kept(self):
        from kasa_sr.ai.agent import detail_allowed
        for f in ("phone", "name", "address", "email"):
            self.assertTrue(detail_allowed(f), f)
        for f in ("password", "momo pin", "card number", "OTP", "bank account number", "pin"):
            self.assertFalse(detail_allowed(f), f)

    def test_remember_asks_and_saves(self):
        host = Host(form(), allow=True)
        saved = {}
        host.remember = lambda k, v: saved.update({k: v})
        host.details = lambda: dict(saved)
        model = scripted([tool("remember_detail", {"field": "Phone", "value": "024 000 0000"})],
                         [tool("my_details")], [tool("finish", {"say": "Saved."})])
        Agent(model, host).run("remember my phone")
        self.assertEqual(saved, {"phone": "024 000 0000"})
        self.assertEqual(len(host.asked), 1)
        self.assertIn("phone: 024 000 0000", model.seen[2]["content"][0]["content"])

    def test_pin_is_refused_without_asking(self):
        host = Host(form(), allow=True)
        host.remember = lambda k, v: self.fail("must not save")
        model = scripted([tool("remember_detail", {"field": "MoMo PIN", "value": "1234"})], [tool("finish", {"say": "x"})])
        Agent(model, host).run("remember my pin")
        self.assertEqual(host.asked, [])

    def test_follow_up_keeps_the_conversation(self):
        host = Host(form())
        model = scripted([tool("look")], [tool("finish", {"say": "One."})], [tool("finish", {"say": "Two."})])
        agent = Agent(model, host)
        self.assertEqual(agent.run("first"), "One.")
        self.assertEqual(agent.run("now the same again"), "Two.")
        texts = [m["content"] for m in agent.messages if m["role"] == "user" and isinstance(m["content"], str)]
        self.assertEqual(texts, ["The person asks: first", "The person asks: now the same again"])
        # every tool call has its result, so the conversation stays valid for the API
        for i, m in enumerate(agent.messages):
            if m["role"] == "assistant" and isinstance(m["content"], list):
                ids = [b["id"] for b in m["content"] if b.get("type") == "tool_use"]
                if ids:
                    nxt = agent.messages[i + 1]["content"]
                    self.assertEqual(ids, [b["tool_use_id"] for b in nxt])

    def test_read_page(self):
        host = Host(form())
        host.read_page = lambda: "A long article."
        model = scripted([tool("read_page")], [tool("finish", {"say": "Summary."})])
        Agent(model, host).run("summarise this page")
        self.assertEqual(model.seen[1]["content"][0]["content"], "A long article.")
