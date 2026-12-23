import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import unittest
from unittest.mock import patch
import krillion_bot
asdf
from playwright.sync_api import sync_playwright

from krillion_bot import Bot, Room, clean_answers, generate, load_bank


FIXTURE = '''
<div class="ds-card"><div class="rnd">CATEGORY 1</div>
<div class="prompt">Name a building material</div></div>
<input aria-label="Your answer" placeholder="someone is up…">
<button aria-label="Send answer" disabled>SEND</button>
<script>
window.submitted = [];
const input = document.querySelector('input');
const button = document.querySelector('button');
input.addEventListener('input', () => button.disabled = !input.value);
button.addEventListener('click', () => {
  submitted.push(input.value);
  input.value = '';
  button.disabled = true;
  // First answer is rejected; second passes the puffer.
  if (submitted.length > 1) input.placeholder = 'someone is up…';
});
</script>
'''


class DataTests(unittest.TestCase):
    @patch("krillion_bot.warm_model", lambda args: None)
    def test_auto_question(self):
        from question_reader import changes
        self.assertEqual(list(changes(["", "12", "12", "One", "One", "ONE", "", "One",
                                       "One", "Two", "Two"])), ["One", "Two"])
        with patch("sys.argv", ["bot", "--assist", "--terminal-only", "--auto-question"]), \
                patch("webbrowser.open_new_tab"), patch("builtins.print"), \
                patch("question_reader.questions", return_value=iter(["A fruit"])), \
                patch("krillion_bot.generate", return_value=["Pear"]) as generate:
            krillion_bot.main()
        self.assertEqual(generate.call_args.args[0], "A fruit")

    def test_assist_uses_default_browser_without_playwright(self):
        with patch("sys.argv", ["bot", "--assist", "--terminal-only", "--bank-only"]), \
                patch("webbrowser.open_new_tab") as browser, \
                patch("krillion_bot.sync_playwright") as automation, \
                patch("builtins.input", side_effect=["Name a building material", ""]), \
                patch("builtins.print") as output:
            krillion_bot.main()
        browser.assert_called_once_with("https://krillion.io/party")
        automation.assert_not_called()
        saved = load_bank(Path("answers.json"))["name a building material"]
        self.assertGreaterEqual(len(saved), 15)
        output.assert_any_call("\n".join(f"{i:2}. {a}" for i, a in enumerate(saved, 1)), flush=True)

    def test_stream_only_shows_complete_distinct_answers(self):
        events = []
        lines = [json.dumps({"response": text}) for text in
                 ['["On', 'des Martenot", "ondes martenot", ', '"Theremin", "incomplete']]
        result = krillion_bot.stream_answers(lines, events.append)
        self.assertEqual(events, [["Ondes Martenot"], ["Ondes Martenot", "Theremin"]])
        self.assertEqual(result, events[-1])

    def test_ranked_refill(self):
        from types import SimpleNamespace
        args = SimpleNamespace(model="test", ollama_url="test")
        ranked = ["Celesta", "Flute"] + [str(i) for i in range(23)]
        with patch("krillion_bot.generate", side_effect=[["Flute", "flute"], ranked]) as gen:
            answers = krillion_bot.ranked_answers("Name an instrument", ["Flute"], args)
        self.assertEqual(gen.call_count, 2)
        self.assertEqual(answers, ["Flute", "Celesta"] + ranked[2:])

    def test_all_sample_categories_have_enough_answers(self):
        for answers in load_bank(Path("answers.json")).values():
            self.assertGreaterEqual(len(answers), 25)

    def test_candidates_are_safe_and_deduplicated(self):
        self.assertEqual(clean_answers([" Adobe ", "adobe", 5, "x" * 61, "a\nb", ""]), ["Adobe"])

    def test_sample_bank_loads(self):
        self.assertIn("name a building material", load_bank(Path("answers.json")))

    def test_ollama_protocol(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                self.server.request_body = request
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({'response': '["Adobe", "Hempcrete"]'}).encode())

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = generate("Name a building material", "test", f"http://127.0.0.1:{server.server_port}")
            self.assertEqual(result, ["Adobe", "Hempcrete"])
            self.assertIn("accepted by Krillion", server.request_body["system"])
            self.assertIn('Question: "Name a building material"', server.request_body["prompt"])
            self.assertIn("up to 30 distinct real, valid answers", server.request_body["prompt"])
            self.assertNotIn("creative", server.request_body["system"] + server.request_body["prompt"])
            self.assertFalse(server.request_body['stream'])
            self.assertEqual(server.request_body['format']['type'], 'array')
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.page = self.browser.new_page()
        self.page.set_content(FIXTURE)
        self.bot = Bot({'name a building material': ['Adobe', 'Hempcrete']}, '', '', True)

    def tearDown(self):
        self.bot.close()
        self.page.close()

    def test_delayed_join_and_verification(self):
        room = Room("Calvin")
        self.page.set_content("<p>Verify you are human</p>")
        self.assertFalse(room.ready(self.page))
        self.page.set_content("""
            <input placeholder="what the ring calls you">
            <button disabled onclick="window.clicks++">▼ TAKE A SEAT ▼</button>
            <script>window.clicks = 0</script>""")
        self.assertFalse(room.ready(self.page))
        self.assertEqual(self.page.locator("input").input_value(), "Calvin")
        self.page.locator("button").evaluate("el => el.disabled = false")
        self.assertFalse(room.ready(self.page))
        self.assertFalse(room.ready(self.page))
        self.assertEqual(self.page.evaluate("clicks"), 1)
        self.page.set_content(FIXTURE)
        self.assertTrue(room.ready(self.page))

    def test_quick_play_once(self):
        room = Room("Calvin", quick_play=True)
        self.page.set_content("""
            <input placeholder="what the ring calls you">
            <button onclick="choices.push('rated')">▶ RATED ◀</button>
            <button onclick="choices.push('quick')">QUICK PLAY</button>
            <script>window.choices = []</script>""")
        self.assertFalse(room.ready(self.page))
        self.assertFalse(room.ready(self.page))
        self.assertEqual(self.page.locator("input").input_value(), "Calvin")
        self.assertEqual(self.page.evaluate("choices"), ["quick"])

    def test_manual_join(self):
        room = Room("Calvin", manual=True)
        self.page.set_content('<input placeholder="what the ring calls you">')
        self.assertFalse(room.ready(self.page))
        self.assertEqual(self.page.locator("input").input_value(), "")
        self.page.set_content(FIXTURE)
        self.assertTrue(room.ready(self.page))

    def test_waits_for_own_turn_then_recovers_from_rejection(self):
        self.bot.tick(self.page)
        self.assertEqual(self.page.evaluate('submitted'), [])
        self.page.locator('input').evaluate("el => el.placeholder = 'your puffer — type!'")
        self.bot.tick(self.page)
        self.assertEqual(self.page.evaluate('submitted'), ['Adobe'])
        self.bot.next_submit = 0
        self.bot.tick(self.page)
        self.assertEqual(self.page.evaluate('submitted'), ['Adobe', 'Hempcrete'])
        self.bot.next_submit = 0
        self.bot.tick(self.page)
        self.assertEqual(self.page.evaluate('submitted'), ['Adobe', 'Hempcrete'])

    def test_category_changes_reset_attempts(self):
        self.page.locator('input').evaluate("el => el.placeholder = 'your puffer — type!'")
        self.bot.tick(self.page)
        self.page.locator('.rnd').evaluate("el => el.textContent = 'CATEGORY 2'")
        self.bot.next_submit = 0
        self.bot.tick(self.page)
        self.assertEqual(self.page.evaluate('submitted'), ['Adobe', 'Adobe'])


if __name__ == '__main__':
    unittest.main()
