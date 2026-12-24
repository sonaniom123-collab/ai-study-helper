from flask import Flask, request
from markupsafe import escape

from core.code_templates import get_code
from core.intent import detect_language, predict_operation
from core.math_solver import solve
from core.programs import find_program, get_program
import re

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

CODE_WORDS = ("program", "code", "java", "python", "c++", "write", "function", "pattern")

STYLE = """
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, "Segoe UI", Roboto, Arial, sans-serif;
  font-size: 16px;
  line-height: 1.55;
  color: #222;
  background: #ffffff;
}
header {
  border-bottom: 1px solid #dddddd;
  background: #fafafa;
}
.inner {
  max-width: 720px;
  margin: 0 auto;
  padding: 0 20px;
}
header .inner {
  padding-top: 12px;
  padding-bottom: 12px;
}
header h1 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
}
main {
  padding-top: 24px;
  padding-bottom: 48px;
}
p.lead {
  margin: 0 0 20px;
  color: #555;
}
label {
  display: block;
  margin-bottom: 6px;
  font-size: 14px;
  color: #555;
}
.row {
  display: flex;
  gap: 8px;
  margin-bottom: 28px;
}
input[type="text"],
input[type="file"] {
  flex: 1 1 auto;
  min-width: 0;
  font: inherit;
  font-size: 15px;
  padding: 8px 10px;
  color: #222;
  background: #fff;
  border: 1px solid #cccccc;
  border-radius: 4px;
}
input[type="text"]:focus {
  outline: none;
  border-color: #1a73e8;
  box-shadow: 0 0 0 2px rgba(26, 115, 232, .2);
}
button {
  font: inherit;
  font-size: 15px;
  padding: 8px 16px;
  color: #fff;
  background: #1a73e8;
  border: 1px solid #1a73e8;
  border-radius: 4px;
  cursor: pointer;
}
button:hover {
  background: #1558b0;
  border-color: #1558b0;
}
h2 {
  margin: 0 0 10px;
  font-size: 17px;
  font-weight: 600;
}
.detected {
  margin: 0 0 12px;
  font-size: 15px;
  color: #555;
}
.detected b {
  color: #222;
}
.back {
  display: inline-block;
  margin-top: 20px;
  color: #1a73e8;
  text-decoration: none;
}
.back:hover {
  text-decoration: underline;
}
pre {
  margin: 0 0 16px;
  padding: 14px 16px;
  background: #f6f8fa;
  border: 1px solid #dddddd;
  border-radius: 4px;
  overflow-x: auto;
  font-family: Consolas, "Courier New", monospace;
  font-size: 14px;
  line-height: 1.5;
  color: #222;
  white-space: pre-wrap;
}
pre.code {
  white-space: pre;
}
.steps {
  margin: 0 0 16px;
  padding: 12px 16px;
  background: #f6f8fa;
  border: 1px solid #dddddd;
  border-radius: 4px;
}
.step {
  padding: 3px 0;
}
.problem {
  margin: 0 0 8px;
  font-weight: 600;
}
hr {
  margin: 24px 0;
  border: 0;
  border-top: 1px solid #dddddd;
}
.note {
  margin: 12px 0 0;
  font-size: 14px;
  color: #555;
}
footer {
  margin-top: 40px;
  padding-top: 14px;
  border-top: 1px solid #dddddd;
  font-size: 13px;
  color: #777;
}
@media (max-width: 600px) {
  .row {
    flex-direction: column;
  }
}
"""

MESSAGE = """
<p>{message}</p>
<a class="back" href="/">&larr; Back</a>
"""


def layout(content):
    return (
        "<!DOCTYPE html>\n"
        "<html lang=\"en\">\n<head>\n"
        "<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<title>AI Study Helper</title>\n"
        f"<style>{STYLE}</style>\n"
        "</head>\n<body>\n"
        "<header><div class=\"inner\"><h1>AI Study Helper</h1></div></header>\n"
        "<main class=\"inner\">\n"
        f"{content}\n"
        "<footer>Built by Om Sonani, B.Tech 5th semester, SSASIT (GTU), Surat.</footer>\n"
        "</main>\n</body>\n</html>\n"
    )


BACK = "<a class=\"back\" href=\"/\">&larr; Back</a>"


def message_page(message):
    return layout(MESSAGE.format(message=message))


PAGE = layout(
    """
<p class="lead">Ask for a program or a math problem, in one box.</p>
<form class="row" action="/go" method="get">
  <label for="q" style="display:none">Question</label>
  <input id="q" type="text" name="q" placeholder="e.g. multiply two numbers in java   or   factorial in c   or   1/2 + 1/3">
  <button type="submit">Ask</button>
</form>
<h2>Or upload a photo of a math problem</h2>
<form class="row" action="/photo" method="post" enctype="multipart/form-data">
  <label for="photo" style="display:none">Photo</label>
  <input id="photo" type="file" name="photo" accept="image/*">
  <button type="submit">Solve photo</button>
</form>
"""
)


def looks_like_math(q):
    t = q.lower()
    has_digit = any("0" <= ch <= "9" for ch in t)
    return has_digit and not any(w in t for w in CODE_WORDS)


def math_page(steps):
    body = "".join(f"<div class=\"step\">{escape(s)}</div>" for s in steps)
    return layout(
        "<p class=\"detected\">Detected: <b>math problem</b></p>"
        f"<div class=\"steps\">{body}</div>"
        f"{BACK}"
    )


def code_page(detected_html, result):
    return layout(
        f"<p class=\"detected\">{detected_html}</p>"
        f"<pre class=\"code\">{escape(result)}</pre>"
        f"{BACK}"
    )


@app.route("/")
def home():
    return PAGE


@app.route("/go")
def go():
    q = request.args.get("q", "").strip()[:200]
    if not q:
        return message_page("Please type something.")

    if looks_like_math(q):
        steps = solve(q)
        if steps:
            return math_page(steps)

    program = find_program(q)
    if program:
        language = detect_language(q)
        result = get_program(program, language)
        return code_page(
            f"Detected: <b>{escape(program)}</b> program in <b>{escape(language)}</b>",
            result,
        )

    label = predict_operation(q)

    if label == "math":
        steps = solve(q)
        if not steps:
            return message_page("I understood this as a math problem, but I can't solve this type yet.")
        return math_page(steps)

    language = detect_language(q)
    result = get_code(label, language)
    return code_page(
        f"Detected: <b>{escape(label)}</b> code in <b>{escape(language)}</b>",
        result,
    )


MATH_CHARS = re.compile(r"[0-9xX+\-*/×÷().=?%\s]+")
def read_and_solve(file):
    """Try several readings of the photo. Prefer a clean math line over a guess."""
    from core.ocr import candidate_texts
    first_text = ""
    fallback = None
    for text in candidate_texts(file):
        first_text = first_text or text
        lines = [l.strip() for l in text.splitlines() if l.strip()][:10]
        solved = [(l, solve(l)) for l in lines]
        solved = [(l, st) for l, st in solved if st]
        if not solved:
            continue
        clean = len(solved) == len(lines) and all(MATH_CHARS.fullmatch(l) for l, _ in solved)
        if clean:
            return text, solved
        if fallback is None:
            fallback = (text, solved)
    if fallback:
        return fallback
    return first_text, []


@app.route("/photo", methods=["POST"])
def photo():
    f = request.files.get("photo")
    if not f or not f.filename:
        return message_page("Please choose a photo first.")
    try:
        text, solved = read_and_solve(f.stream)
    except Exception as e:
        return message_page(f"Could not read the photo: {escape(e)}")

    if not text:
        return message_page("No text found in the photo. Try a clearer, closer picture.")

    out = [
        "<h2>Text read from the photo:</h2>",
        f"<pre>{escape(text)}</pre>",
    ]
    for line, steps in solved:
        body = "".join(f"<div class=\"step\">{escape(x)}</div>" for x in steps)
        out.append(
            f"<hr>"
            f"<p class=\"problem\">Problem: {escape(line)}</p>"
            f"<div class=\"steps\">{body}</div>"
        )
    if not solved:
        out.append("<p class=\"note\">I could read the text, but I could not solve it yet.</p>")
    out.append(
        "<p class=\"note\">If the text above is wrong, try a clearer or larger photo.</p>"
        f"{BACK}"
    )
    return layout("".join(out))


if __name__ == "__main__":
    app.run(debug=True)
