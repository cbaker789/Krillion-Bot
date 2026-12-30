import unittest
from types import SimpleNamespace
from unittest.mock import patch

from krillion_bot import ranked_answers
from question_reader import category, changes


class FeedTests(unittest.TestCase):
    def test_passing_banner_does_not_create_a_question(self):
        prompt = "Name an animal"
        def read(*lines):
            return category([(line, .5, .7 - i*.06, .045) for i, line in enumerate(lines)])
        frames = [read(prompt), read(prompt + " · Passing the puffer y"),
                  read(prompt, "PASSING THE PUFFER Y"), read(prompt, "Passing the", "puffer y")]
        self.assertEqual(frames, [prompt]*4)
        self.assertEqual(list(changes(frames)), [prompt])
        self.assertEqual(read("Passing the puffer y"), "")
        self.assertEqual(read("Name a type of", "Passing the puffer y"), "")

    def test_passes_the_puffer_is_not_part_of_the_prompt_or_answers(self):
        from krillion_bot import clean_answers
        prompt = "Name a fruit"
        for lines in [(prompt, "Calvin passes the puffer"),
                      (prompt, "Calvin passes", "the puffer to Alex"),
                      (prompt + " · Calvin passes the puffer",),
                      (prompt + " PASSES THE PUFFER",),
                      ("Name a", "fruit · Alex passes the puffer"),
                      ("Name a", "fruit", "Alex passes the puffer")]:
            with self.subTest(lines=lines):
                self.assertEqual(category([(t, .5, .7-i*.06, .045)
                                           for i, t in enumerate(lines)]), prompt)
        self.assertEqual(clean_answers(["Alex passes the puffer", "Pufferfish"]), ["Pufferfish"])

    def test_feed_only_appends_during_refill_and_failure(self):
        events = []
        def generate(*args, seeds, on_update):
            if len(seeds) == 1:
                on_update(["Oud", "Passing the puffer y"])
                on_update(["Oud", "flute", "Harp"])
                return ["Harp", "Oud"]
            on_update(["Cello", "Harp"])
            raise OSError("stream interrupted")
        with patch("krillion_bot.generate", generate), self.assertLogs("krillion", "WARNING"):
            result = ranked_answers("Name an instrument", ["Flute"],
                                    SimpleNamespace(model="", ollama_url=""), events.append)
        self.assertEqual(result, ["Flute", "Oud", "Harp", "Cello"])
        self.assertEqual(events, [result[:2], result[:3], result])

    def test_instructions_stay_out_of_display(self):
        import io
        import json
        from krillion_bot import show_feed
        feed = SimpleNamespace(stdin=io.StringIO(), poll=lambda: None)
        question = "Name a musical instrument"
        with patch("sys.stdout", new_callable=io.StringIO) as terminal:
            show_feed(feed, question, ["Oud"], "")
        self.assertEqual(json.loads(feed.stdin.getvalue())[0], question)
        for output in (terminal.getvalue(), feed.stdin.getvalue()):
            self.assertNotIn("accepted by Krillion", output)
            self.assertIn("Oud", output)

    def test_limit_preserves_first_answers(self):
        with patch("krillion_bot.generate", return_value=[f"entry {n}" for n in range(40)]):
            answers = ranked_answers("Test", ["First"], SimpleNamespace(model="", ollama_url=""))
        self.assertEqual(len(answers), 30)
        self.assertEqual(answers[0], "First")

    def test_new_question_cancels_old_stream(self):
        import threading
        from krillion_bot import LiveSuggestions
        started, release = threading.Event(), threading.Event()
        args = SimpleNamespace(bank_only=False, auto_question=True, model="", ollama_url="")
        live = LiveSuggestions(None, {}, args)
        def fake(question, saved, args, progress):
            if question == "Name a fruit":
                started.set()
                release.wait(3)
                progress(["Pear"])
                return ["Pear"]
            progress(["Oud"])
            return ["Oud"]
        with patch("krillion_bot.ranked_answers", fake), patch("builtins.print"), \
                patch("krillion_bot.update_window") as output:
            live.start("Name a fruit")
            old = live.worker
            self.assertTrue(started.wait(2))
            live.start("Name an instrument")
            live.worker.join(2)
            release.set()
            old.join(2)
            self.assertNotIn("Pear", str(output.call_args_list))
            self.assertIn("Oud", str(output.call_args_list))

    def test_question_capture_and_constraints(self):
        from krillion_bot import fits_question
        first = ("Name a food", .35, .6, .04)
        full = category([first, ("that starts with B", .65, .6, .04)])
        self.assertEqual(full, "Name a food that starts with B")
        self.assertTrue(fits_question(full, "Bread"))
        self.assertFalse(fits_question(full, "Apple"))
        self.assertFalse(fits_question("Name a fruit ending with the letter E", "Pear"))
        self.assertEqual(category([first, ("that starts with", .45, .54, .04)]), "")
        self.assertEqual(list(changes([full, "", full])), [full])

    def test_split_english_card(self):
        from krillion_bot import fits_question
        lines = [('CATEGORY', .336, .803, .01), ('Name', .324, .772, .019),
                 ('an', .366, .771, .012), ('"atter"', .337, .746, .025),
                 ('English word containing', .52, .77, .023),
                 ('any answer passes the puffer', .415, .715, .012),
                 ('CHAT', .79, .77, .02)]
        prompt = category(lines)
        self.assertEqual(prompt, 'Name an English word containing "atter"')
        self.assertEqual(category(lines[:3] + lines[4:]), "")
        with patch("krillion_bot.generate") as ai:
            words = ranked_answers(prompt, [], None)
            ai.assert_not_called()
        self.assertGreaterEqual(len(words), 15)
        self.assertTrue(all("atter" in word for word in words))
        self.assertFalse(fits_question(prompt, "later"))
        self.assertFalse(fits_question(prompt, "a platter"))

    def test_word_positions(self):
        from krillion_bot import fits_question
        for op, yes, no in [('starting with', 'shatter', 'fish'),
                            ('ending with', 'fish', 'shatter')]:
            question = f'Name an English word {op} “sh”'
            self.assertTrue(fits_question(question, yes))
            self.assertFalse(fits_question(question, no))

    def test_deceased_musician_card(self):
        from krillion_bot import deceased_musician_prompt, LiveSuggestions
        lines = [('CATEGORY', .339, .803, .01), ('Name', .323, .772, .019),
                 ('a musician that', .522, .771, .027), ('passed away', .44, .741, .028),
                 ('puffer', .497, .715, .015)]
        prompt = category(lines)
        self.assertEqual(prompt, "Name a musician that passed away")
        self.assertEqual(category(lines[:3] + lines[4:]), "")
        self.assertTrue(deceased_musician_prompt("Name a musician who has passed away."))
        self.assertFalse(deceased_musician_prompt(prompt + " in 2016"))
        self.assertFalse(deceased_musician_prompt("Name a musician"))
        args = SimpleNamespace(bank_only=False, auto_question=True)
        with patch("krillion_bot.generate") as ai, patch("krillion_bot.show_feed") as show:
            LiveSuggestions(None, {prompt.lower(): ["Wrong"]}, args).start(prompt)
            answers = show.call_args.args[2]
            self.assertEqual(len(set(answers)), 30)
            self.assertIn("John Coltrane", answers)
            self.assertNotIn("Wrong", answers)
            ai.assert_not_called()

    def test_non_sports_balls(self):
        from krillion_bot import LiveSuggestions, category_answers
        args = SimpleNamespace(bank_only=False, auto_question=True)
        for prompt in ("Name a type of ball outside of sports",
                       "Name a ball outside of any sport"):
            with patch("krillion_bot.generate") as ai, patch("krillion_bot.show_feed") as show:
                LiveSuggestions(None, {prompt.lower(): ["Golf ball"]}, args).start(prompt)
                answers = show.call_args.args[2]
                self.assertEqual(answers, ranked_answers(prompt, ["Football"], args))
                self.assertIn("Cotton ball", answers)
                self.assertGreaterEqual(len(set(answers)), 15)
                self.assertFalse(set(answers) & {"Golf ball", "Billiard ball", "Baseball", "Football"})
                ai.assert_not_called()
        self.assertIsNone(category_answers("Name a type of ball used in sports"))

    def test_brazil_neighbors(self):
        from krillion_bot import category_answers
        with patch("krillion_bot.generate") as ai:
            for prompt in ["Name a country that borders Brazil", "a country that borders brazil",
                           "Name a country which shares a land border with Brazil."]:
                names = ranked_answers(prompt, ["Chile", "Ecuador"], None)
                self.assertEqual(set(names), {"Suriname", "Guyana", "Paraguay", "Uruguay",
                    "Bolivia", "Venezuela", "Colombia", "Peru", "Argentina", "France"})
            ai.assert_not_called()
        self.assertIsNone(category_answers("Name a country that borders Brazil and Argentina"))
        self.assertEqual(category([("Name a country that borders", .5, .7, .04)]), "")

    def test_ending_in_oe(self):
        from krillion_bot import fits_question
        card = [("CATEGORY", .33, .803, .01), ("Name", .32, .772, .019),
                ("an English word ending in", .51, .771, .022),
                ("“oe”", .34, .744, .024), ("any answer passes the puffer", .415, .715, .012)]
        self.assertEqual(category(card), "Name an English word ending in “oe”")
        with patch("krillion_bot.generate") as ai:
            for prompt in [category(card), "english word ending in oe",
                           'Name an English word that ends with the letters "OE".']:
                words = ranked_answers(prompt, ["poem"], None)
                self.assertGreaterEqual(len(words), 15)
                self.assertIn("oboe", words)
                self.assertTrue(all(w.endswith("oe") and len(w) > 2 for w in words))
                self.assertFalse(fits_question(prompt, "poem"))
            ai.assert_not_called()

    def test_refills_past_fifteen_without_moving_answers(self):
        expected = [f"Example {i}" for i in range(25)]
        batches = [expected[:15], expected[14:20], expected[19:]]
        events = []
        with patch("krillion_bot.generate", side_effect=batches) as model:
            result = ranked_answers("Name a thing", [], SimpleNamespace(model="", ollama_url=""), events.append)
        self.assertEqual(result, expected)
        self.assertEqual(events, [expected[:15], expected[:20], expected])
        self.assertEqual(model.call_args.kwargs["seeds"], expected[:20])

    def test_duplicates_stop_without_padding(self):
        with patch("krillion_bot.generate", return_value=["Pear", "pear"]) as model:
            result = ranked_answers("Name a fruit", ["Pear"], SimpleNamespace(model="", ollama_url=""))
        self.assertEqual(result, ["Pear"])
        self.assertEqual(model.call_count, 2)

    def test_local_and_letter_answers(self):
        from krillion_bot import LiveSuggestions, ROOT, load_bank, saved_suggestions
        bank = load_bank(ROOT / "answers.json")
        self.assertEqual(saved_suggestions(bank, "Name a fruit ending in O"), ["Pomelo", "Mango"])
        # A full saved list need not invoke Ollama.
        with patch("krillion_bot.show_feed") as show, patch("krillion_bot.generate") as ai:
            live = LiveSuggestions(None, bank, SimpleNamespace(auto_question=False, bank_only=False))
            live.start("Name a musical instrument")
            self.assertEqual(len(show.call_args.args[2]), 25)
            live.start("Name a country with the letter H in its name (ignore the word the*)")
            names = show.call_args.args[2]
            self.assertIn("Bhutan", names)
            self.assertTrue(all("h" in name.lower().replace(" the ", " ") for name in names))
            self.assertNotIn("Brazil", names)
            ai.assert_not_called()

    def test_stream_stops_at_target(self):
        import krillion_bot as k
        import json
        def lines():
            yield json.dumps({"response": json.dumps([str(n) for n in range(25)])})
            self.fail("read past the target")
        def stream(*args, **kwargs):
            return k.stream_answers(lines(), kwargs["on_update"])
        with patch("krillion_bot.generate", stream):
            result = ranked_answers("Test", [], SimpleNamespace(model="", ollama_url=""))
        self.assertEqual(len(result), 25)
