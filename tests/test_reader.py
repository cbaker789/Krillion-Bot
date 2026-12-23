import sys
import unittest


@unittest.skipUnless(sys.platform == "darwin", "Apple Vision requires macOS")
class ReaderTest(unittest.TestCase):
    def test_png(self):
        import AppKit as A
        from question_reader import recognize
        im = A.NSImage.alloc().initWithSize_((650, 90))
        im.lockFocus()
        A.NSColor.whiteColor().setFill()
        A.NSRectFill(((0, 0), (650, 90)))
        text = "Name a building material"
        A.NSString.stringWithString_(text).drawAtPoint_withAttributes_((15, 20), {
            A.NSFontAttributeName: A.NSFont.systemFontOfSize_(36),
            A.NSForegroundColorAttributeName: A.NSColor.blackColor()})
        im.unlockFocus()
        bitmap = A.NSBitmapImageRep.imageRepWithData_(im.TIFFRepresentation())
        png = bitmap.representationUsingType_properties_(A.NSBitmapImageFileTypePNG, {})
        self.assertEqual(recognize(bytes(png)), text)


class DetectionTest(unittest.TestCase):
    def test_window(self):
        from question_reader import game_window
        window = dict(kCGWindowOwnerName="Safari", kCGWindowNumber=15,
                      kCGWindowName="Puffer Party · Krillion", kCGWindowLayer=0)
        others = [dict(window, kCGWindowOwnerName="Terminal"),
                  dict(window, kCGWindowName="Mail")]
        self.assertIsNone(game_window(others))
        self.assertEqual(game_window(others + [window]), 15)

    def test_game_before_lobby_and_ocr_typo(self):
        from question_reader import category, game_window
        lobby = dict(kCGWindowOwnerName="Safari", kCGWindowNumber=11, kCGWindowLayer=0,
                     kCGWindowName="Puffer Party · Multiplayer Category Game · Krillion")
        game = dict(lobby, kCGWindowNumber=12, kCGWindowName="Puffer Party · Krillion")
        self.assertEqual(game_window([lobby, game]), 12)
        self.assertEqual(game_window([lobby]), 11)
        self.assertEqual(category([("Nane a farm animal", .5, .4, .05)]), "Name a farm animal")
        self.assertEqual(category([("Nane an answer and pass the puffer", .5, .4, .05)]), "")

    def test_long_prompt(self):
        from question_reader import category
        lines = ["What would you", "take on a trip", "to the beach with", "your best friend?"]
        self.assertEqual(category([(line, .5, .7-i*.06, .045)
                                   for i, line in enumerate(lines)]), " ".join(lines))

    def test_multiline(self):
        from question_reader import category
        self.assertEqual(category([("CATEGORY 2", .5, .8, .03),
                                   ("Name a part", .5, .7, .05),
                                   ("of a computer", .5, .63, .05),
                                   ("Your answer", .5, .55, .05)]), "Name a part of a computer")
        self.assertEqual(category([("YOUR NAME", .5, .5, .04),
                                   ("Verify you are human", .5, .3, .05)]), "")

    @unittest.skipUnless(sys.platform == "darwin", "Apple Vision requires macOS")
    def test_automatic_suggestions(self):
        import AppKit as A
        import Quartz
        import subprocess
        import krillion_bot
        from pathlib import Path
        from unittest.mock import patch
        im = A.NSImage.alloc().initWithSize_((1100, 850))
        im.lockFocus()
        A.NSColor.blackColor().setFill()
        A.NSRectFill(((0, 0), (1100, 850)))
        for text, y, n in [('PUFFER PARTY', 740, 18), ('CATEGORY 2', 590, 18),
                           ('Name a building', 510, 38), ('material', 458, 38),
                           ('Your answer', 300, 18)]:
            attrs = {A.NSFontAttributeName: A.NSFont.boldSystemFontOfSize_(n),
                     A.NSForegroundColorAttributeName: A.NSColor.whiteColor()}
            t = A.NSString.stringWithString_(text)
            t.drawAtPoint_withAttributes_(((1100-t.sizeWithAttributes_(attrs).width)/2, y), attrs)
        im.unlockFocus()
        bitmap = A.NSBitmapImageRep.imageRepWithData_(im.TIFFRepresentation())
        png = bytes(bitmap.representationUsingType_properties_(A.NSBitmapImageFileTypePNG, {}))

        def fake(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(png)
            return subprocess.CompletedProcess(cmd, 0)

        with (patch('sys.argv', ['bot', '--assist', '--terminal-only', '--auto-question', '--bank-only']),
              patch('webbrowser.open_new_tab'),
              patch.object(Quartz, 'CGPreflightScreenCaptureAccess', return_value=True),
              patch('question_reader.current_window', side_effect=[15, 15, 15, 15, 15, KeyboardInterrupt]),
              patch('subprocess.run', fake), patch('builtins.input', side_effect=AssertionError),
              patch('builtins.print') as output):
            krillion_bot.main()
        self.assertIn("Rammed earth", str(output.call_args_list))
