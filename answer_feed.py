"""Floating, read-only companion for the Krillion assist command."""
import json
import queue
import sys
import threading
import tkinter as tk
from tkinter.scrolledtext import ScrolledText


def main():
    root = tk.Tk()
    root.title("Krillion • Answer feed")
    root.attributes("-topmost", True)
    root.geometry(f"365x{min(690, root.winfo_screenheight()-120)}-24+60")
    root.minsize(275, 300)
    root.configure(bg="#102631")
    heading = tk.Label(root, text="PUFFER PARTY    /    LIVE FEED", fg="#70e2cc",
                       bg="#102631", font=("Helvetica", 12, "bold"), anchor="w")
    heading.pack(fill="x", padx=16, pady=(16, 4))
    body = ScrolledText(root, wrap="word", bg="#102631", fg="#f4f7fc", bd=0,
                        highlightthickness=0, padx=16, pady=10, font=("Helvetica", 16))
    body.pack(fill="both", expand=True)
    body.tag_config("question", font=("Helvetica", 20, "bold"), spacing3=12)
    body.tag_config("status", foreground="#a6c4d2", font=("Helvetica", 13), spacing3=10)
    body.tag_config("rank", foreground="#70e2cc", font=("Menlo", 13), spacing3=5)
    body.tag_config("answer", spacing3=5, lmargin2=38)
    events = queue.Queue()

    def receive():
        for line in sys.stdin:
            events.put(json.loads(line))
        events.put(None)

    status_label = tk.Label(root, bg="#102631", fg="#a6c4d2", font=("Helvetica", 13),
                            anchor="w", wraplength=315, justify="left")
    status_label.pack(before=body.frame, fill="x", padx=16)
    previous = None
    shown = set()

    def refresh():
        nonlocal previous
        while not events.empty():
            event = events.get()
            if event is None:
                root.destroy()
                return
            question, status, answers = event
            status_label.configure(text=status)
            if question == "Waiting for a question":
                continue
            body.configure(state="normal")
            new_section = previous != question
            if new_section:
                if previous is not None:
                    body.insert("end", "\n")
                body.mark_set("current_question", "end-1c")
                body.mark_gravity("current_question", "left")
                body.insert("end", question + "\n", "question")
                previous = question
                shown.clear()
            # Keep the current heading in view as a new section grows.
            follow = body.compare("@0,0", "<=", "current_question") and body.yview()[1] >= .999
            for answer in answers:
                key = " ".join(answer.casefold().split())
                if key in shown:
                    continue
                shown.add(key)
                body.insert("end", f"{len(shown):02}  ", "rank")
                body.insert("end", answer + "\n", "answer")
            if new_section or follow:
                body.yview("current_question")
            body.configure(state="disabled")
        root.after(100, refresh)

    threading.Thread(target=receive, daemon=True).start()
    refresh()
    root.mainloop()


if __name__ == "__main__":
    main()
