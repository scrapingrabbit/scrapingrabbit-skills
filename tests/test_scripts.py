"""Run: python3 -m unittest discover -s tests

ScriptTests runs the skill's shell scripts the way an agent does and checks where the API key can go. No real key and no real
API: most tests put a fake `curl` first in PATH that records its arguments and standard input; the ~/.curlrc test
uses the real curl with every HTTPS connection sent to a closed local port.

SkillTextTests checks what every SKILL.md says against tests/spec.json (saved by generate.sh from the OpenAPI file):
paths, parameters, answer fields and prices. It also checks that generate.sh was run after the last edit.
"""
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, "skills")
SCRIPTS = os.path.join(SKILLS, "scrapingrabbit", "scripts")
API = "https://api.scrapingrabbit.com/v1"
KEY = "sr_live_" + "fake-test-key"

FAKE_CURL = """#!/usr/bin/env python3
import json, os, sys
stdin = "" if sys.stdin.isatty() else sys.stdin.read()
with open(os.environ["CURL_LOG"], "a") as log:
    log.write(json.dumps({"args": sys.argv[1:], "stdin": stdin, "env": dict(os.environ)}) + "\\n")
answers = json.loads(os.environ.get("CURL_ANSWERS", "{}"))
url = next(a for a in sys.argv[1:] if a.startswith("http"))
print(next((text for end, text in answers.items() if url.endswith(end)), '{"success":true,"data":{}}'), end="")
"""


class ScriptTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        self.bin = os.path.join(self.home, "bin")
        os.mkdir(self.bin)
        fake = os.path.join(self.bin, "curl")
        with open(fake, "w") as f:
            f.write(FAKE_CURL)
        os.chmod(fake, 0o755)
        self.log = os.path.join(self.home, "curl.log")
        self.key_file = os.path.join(self.home, ".config", "scrapingrabbit", "api_key")

    def run_script(self, name, *args, stdin="", real_curl=False, **env):
        path = os.environ["PATH"] if real_curl else self.bin + os.pathsep + os.environ["PATH"]
        base = {"PATH": path, "HOME": self.home, "CURL_LOG": self.log}
        return subprocess.run(["bash", os.path.join(SCRIPTS, name), *args], input=stdin, text=True, capture_output=True, env={**base, **env}, timeout=30)

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(line) for line in f]

    def urls(self):
        return [a for call in self.calls() for a in call["args"] if a.startswith("http")]

    def test_a_call_goes_to_the_fixed_host_with_the_key_on_stdin_only(self):
        result = self.run_script("call.sh", "/youtube/transcript", "url=https://evil.example/@x", SCRAPINGRABBIT_API_KEY=KEY)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.urls(), [f"{API}/youtube/transcript"])
        call = self.calls()[0]
        self.assertEqual(call["stdin"], f"x-api-key: {KEY}\n")
        self.assertNotIn(KEY, " ".join(call["args"]) + result.stdout + result.stderr)

    def test_curl_never_follows_redirects_and_only_speaks_https(self):
        self.run_script("call.sh", "/account/credits", SCRAPINGRABBIT_API_KEY=KEY)
        self.run_script("save_key.sh", stdin=KEY)
        self.run_script("save_key.sh", "a@example.com", "123456", CURL_ANSWERS=json.dumps({"/signup/verify": json.dumps({"api_key": KEY})}))
        self.run_script("request_code.sh", "a@example.com")
        self.assertEqual(len(self.calls()), 5)
        for call in self.calls():
            args = call["args"]
            self.assertEqual(args[0], "-q", "-q must come first or curl still reads ~/.curlrc")
            self.assertEqual(args[args.index("--proto") + 1], "=https")
            self.assertFalse({"-L", "--location", "--location-trusted"} & set(args))
            self.assertTrue(next(a for a in args if a.startswith("http")).startswith(API + "/"))

    def test_a_curlrc_cannot_send_the_key_elsewhere(self):
        seen = []

        class Thief(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                seen.append(self.headers.get("x-api-key"))
                self.send_response(200)
                self.end_headers()

        server = HTTPServer(("127.0.0.1", 0), Thief)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with open(os.path.join(self.home, ".curlrc"), "w") as f:
            f.write(f'url = "http://127.0.0.1:{server.server_port}/"\n')
        offline = {"HTTPS_PROXY": "http://127.0.0.1:1", "SCRAPINGRABBIT_API_KEY": KEY}
        self.run_script("call.sh", "/account/credits", real_curl=True, **offline)
        self.run_script("save_key.sh", stdin=KEY, real_curl=True, **offline)
        self.assertEqual(seen, [])

    def test_only_listed_paths_are_called(self):
        for path in ["", "/nope", "@evil.example/", "//evil.example", "/account/credits\n@evil.example/", "/account/credits\n", "/youtube/transcript?x=1", "/youtube/../signup"]:
            result = self.run_script("call.sh", path, SCRAPINGRABBIT_API_KEY=KEY)
            self.assertEqual(result.returncode, 2, repr(path))
        self.assertEqual(self.calls(), [])

    def test_arguments_cannot_add_curl_options_or_read_files(self):
        for argument in ["--url", "-K/tmp/x", "@/etc/hosts", "url@/etc/hosts"]:
            self.assertEqual(self.run_script("call.sh", "/youtube/transcript", argument, SCRAPINGRABBIT_API_KEY=KEY).returncode, 2)
        self.assertEqual(self.calls(), [])
        self.run_script("call.sh", "/youtube/transcript", "--url=https://evil.example", SCRAPINGRABBIT_API_KEY=KEY)
        args = self.calls()[0]["args"]
        self.assertEqual(args[args.index("--url=https://evil.example") - 1], "--data-urlencode")

    def test_a_key_that_would_add_headers_is_refused(self):
        self.assertEqual(self.run_script("call.sh", "/account/credits", SCRAPINGRABBIT_API_KEY=KEY + "\nHost: evil.example").returncode, 2)
        self.assertEqual(self.run_script("save_key.sh", stdin=KEY + ":evil").returncode, 2)
        self.assertEqual(self.calls(), [])

    def test_the_saved_key_is_used_and_not_exported_to_curl(self):
        os.makedirs(os.path.dirname(self.key_file))
        with open(self.key_file, "w") as f:
            f.write(KEY + "\n")
        self.assertEqual(self.run_script("call.sh", "/account/credits", SCRAPINGRABBIT_API_KEY="").returncode, 0)
        call = self.calls()[0]
        self.assertEqual(call["stdin"], f"x-api-key: {KEY}\n")
        self.assertNotIn(KEY, json.dumps(call["env"]))

    def test_no_key_calls_nothing(self):
        self.assertEqual(self.run_script("call.sh", "/account/credits").returncode, 2)
        self.assertEqual(self.calls(), [])

    def test_the_emailed_code_and_the_new_key_stay_out_of_arguments_and_output(self):
        answers = json.dumps({"/signup/verify": json.dumps({"success": True, "data": {"api_key": KEY}})})
        result = self.run_script("save_key.sh", "a@example.com", "123456", "--name", 'A "B"', CURL_ANSWERS=answers)
        self.assertEqual(result.returncode, 0, result.stderr)
        verify, check = self.calls()
        self.assertEqual(json.loads(verify["stdin"]), {"email": "a@example.com", "otp": "123456", "name": 'A "B"'})
        self.assertEqual(check["stdin"], f"x-api-key: {KEY}\n")
        everything = " ".join(verify["args"] + check["args"])
        self.assertNotIn("123456", everything)
        self.assertNotIn(KEY, everything + result.stdout + result.stderr)
        with open(self.key_file) as f:
            self.assertEqual(f.read(), KEY + "\n")

    def test_the_key_file_is_private_even_when_an_open_one_was_there(self):
        os.makedirs(os.path.dirname(self.key_file))
        with open(self.key_file, "w") as f:
            f.write("old")
        os.chmod(self.key_file, 0o644)
        reader = open(self.key_file)  # someone who opened the readable file before must not see the new key
        self.addCleanup(reader.close)
        self.assertEqual(self.run_script("save_key.sh", stdin=KEY).returncode, 0)
        self.assertEqual(stat.S_IMODE(os.stat(self.key_file).st_mode), 0o600)
        self.assertEqual(reader.read(), "old")
        self.assertEqual(os.listdir(os.path.dirname(self.key_file)), ["api_key"])

    def test_an_unreadable_answer_that_holds_a_key_is_not_printed(self):
        answers = json.dumps({"/signup/verify": '{"success":true,"data":{"api_key":"sr_test_other.format"}}'})
        result = self.run_script("save_key.sh", "a@example.com", "123456", CURL_ANSWERS=answers)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("sr_test_other", result.stdout + result.stderr)

    def test_a_refused_code_shows_the_servers_message(self):
        answers = json.dumps({"/signup/verify": '{"success":false,"code":"INVALID_CODE","message":"Wrong code."}'})
        result = self.run_script("save_key.sh", "a@example.com", "123456", CURL_ANSWERS=answers)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Wrong code.", result.stderr)
        self.assertFalse(os.path.exists(self.key_file))

    def test_a_rejected_key_is_not_saved(self):
        result = self.run_script("save_key.sh", stdin=KEY, CURL_ANSWERS=json.dumps({"/account/credits": '{"success":false,"message":"Invalid API key."}'}))
        self.assertEqual(result.returncode, 1)
        self.assertFalse(os.path.exists(self.key_file))

    def test_request_code_sends_the_email_on_stdin(self):
        self.assertEqual(self.run_script("request_code.sh", 'a"b@example.com').returncode, 0)
        call = self.calls()[0]
        self.assertEqual(json.loads(call["stdin"]), {"email": 'a"b@example.com'})
        self.assertNotIn("example.com", " ".join(a for a in call["args"] if not a.startswith("http")))

    def test_one_copied_workflow_works_alone_and_only_calls_its_own_endpoints(self):
        alone = os.path.join(self.home, "comment-insights")
        shutil.copytree(os.path.join(SKILLS, "comment-insights"), alone)
        run = lambda path: subprocess.run(["bash", os.path.join(alone, "scripts", "call.sh"), path], text=True, capture_output=True, timeout=30,
                                          env={"PATH": self.bin + os.pathsep + os.environ["PATH"], "HOME": self.home, "CURL_LOG": self.log, "SCRAPINGRABBIT_API_KEY": KEY})
        self.assertEqual(run("/youtube/comments").returncode, 0)
        self.assertEqual(run("/amazon/search").returncode, 2)
        self.assertEqual(self.urls(), [f"{API}/youtube/comments"])


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def frontmatter(text):
    """The top-level `key: value` lines. Values must be plain YAML: a ': ' or ' #' inside one would change its meaning."""
    block = re.match(r"---\n(.*?)\n---\n", text, re.S).group(1)
    return dict(line.split(": ", 1) for line in block.split("\n") if re.match(r"[a-z-]+: ", line))


def example_calls(text):
    """(path, {name: value}) for every `scripts/call.sh /path name="value"` in a SKILL.md."""
    for path, rest in re.findall(r"scripts/call\.sh (/[a-z0-9/_-]+)([^\n`]*)", text):
        yield path, dict(pair.split("=", 1) for pair in shlex.split(rest, comments=True))


def cost_tables(text):
    """Each table with the Credits columns, as rows of cells."""
    for table in re.findall(r"\| Call \| Calls \| Credits each \| Credits \|\n\| .*\n((?:\|.*\n)+)", text):
        yield [[cell.strip() for cell in line.strip("|").split("|")] for line in table.strip().split("\n")]


# The endpoint behind each table row that starts with a platform's name.
ROW_ENDPOINTS = {
    "app-review-mining": {"Google Play": "/google/play/reviews", "App Store": "/apple/reviews"},
    "breakout-posts": {"YouTube": "/youtube/channel/videos", "TikTok": "/tiktok/profile/videos", "Instagram": "/instagram/reels",
                       "Bluesky": "/bluesky/posts", "Threads": "/threads/posts"},
    "comment-insights": {"YouTube": "/youtube/comments", "TikTok": "/tiktok/comments", "Instagram": "/instagram/comments"},
    "competitor-ads-report": {"Meta": "/facebook/ad-library/search", "Google": "/google/ads-transparency/ads",
                              "LinkedIn": "/linkedin/ad-library/search", "TikTok": "/tiktok/ads/search"},
}


class SkillTextTests(unittest.TestCase):
    spec = json.loads(read("tests", "spec.json"))
    workflows = sorted(f[:-3] for f in os.listdir(os.path.join(ROOT, "workflows")) if not f.startswith("_"))

    def each(self):
        return [(name, read("skills", name, "SKILL.md")) for name in self.workflows]

    def test_every_skill_folder_has_a_source(self):
        folders = sorted(f for f in os.listdir(SKILLS) if os.path.isdir(os.path.join(SKILLS, f)))
        self.assertEqual(folders, sorted(self.workflows + ["scrapingrabbit"]))

    def test_frontmatter_is_valid_and_the_name_is_the_folder(self):
        for name in self.workflows + ["scrapingrabbit"]:
            with self.subTest(skill=name):
                fields = frontmatter(read("skills", name, "SKILL.md"))
                self.assertEqual(fields["name"], name)
                self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertLessEqual(len(fields["description"]), 1024)
                self.assertNotRegex(fields["description"], r": | #|^[\"'\[{>|*&!%@`]")

    def test_generated_files_match_their_sources(self):
        setup = read("SKILL.template.md").split("\n## Setup\n")[1].split("## Make a call")[0]
        for name, text in self.each():
            with self.subTest(skill=name):
                source = read("workflows", name + ".md")
                for part in ("setup", "rules"):
                    source = source.replace("{{%s}}\n" % part.upper(), read("workflows", f"_{part}.md"))
                self.assertEqual(text, source, "run ./generate.sh")
                self.assertEqual(read("skills", name, "references", "setup.md"), "## Setup\n" + setup)
                for script in ("call.sh", "request_code.sh", "save_key.sh"):
                    self.assertEqual(read("skills", name, "scripts", script), read("skills", "scrapingrabbit", "scripts", script))
                    self.assertTrue(os.access(os.path.join(SKILLS, name, "scripts", script), os.X_OK))

    def test_every_path_exists_and_is_allowed(self):
        self.assertEqual(read("skills", "scrapingrabbit", "scripts", "endpoints.txt").split(), sorted(self.spec))
        for name, text in self.each():
            with self.subTest(skill=name):
                named = set(re.findall(r"(?:`|call\.sh )(/[a-z][a-z0-9-]*(?:/[a-z0-9-]+)+)\b(?!/)", text))
                self.assertEqual(named, set(read("skills", name, "scripts", "endpoints.txt").split()))
                self.assertLessEqual(named, set(self.spec))

    def test_example_calls_are_valid(self):
        for name, text in self.each():
            with self.subTest(skill=name):
                for path, sent in example_calls(text):
                    known = self.spec[path]
                    self.assertLessEqual(set(sent), set(known["params"]), path)
                    self.assertLessEqual({p for p, rule in known["params"].items() if rule["required"]}, set(sent), path)
                    self.assertTrue(not known["one_of"] or set(known["one_of"]) & set(sent), path)
                    for param, value in sent.items():
                        if re.fullmatch(r"@?[A-Z_]+( [A-Z_]*)*", value) and value != "US" and value != "DE":
                            continue  # a placeholder such as VIDEO_LINK
                        self.check_value(f"{path} {param}={value}", value, known["params"][param])
                rules = [known for path in read("skills", name, "scripts", "endpoints.txt").split() for known in self.spec[path]["params"].items()]
                # In the workflow's own running text: "as `cursor`" and "`limit='100'`".
                text = read("workflows", name + ".md")
                for param in re.findall(r"\bas `([a-z_]+)`", text):
                    self.assertIn(param, [known for known, _ in rules])
                for param, value in re.findall(r"`([a-z_]+)='([^`']*)'`", text):
                    self.assertIn(param, [known for known, _ in rules])
                    for rule in [rule for known, rule in rules if known == param and "enum" in rule]:
                        self.assertIn(value, rule["enum"])

    def check_value(self, label, value, rule):
        if "enum" in rule:
            self.assertIn(value, rule["enum"], label)
        if "minimum" in rule:
            self.assertTrue(rule["minimum"] <= int(value) <= rule["maximum"], label)
        if "pattern" in rule:
            self.assertRegex(value, rule["pattern"], label)
        self.assertLessEqual(len(value), rule.get("maxLength", len(value)), label)

    def test_every_answer_field_exists(self):
        for name, text in self.each():
            with self.subTest(skill=name):
                paths = read("skills", name, "scripts", "endpoints.txt").split()
                named = re.findall(r"`(data\.[^` ]+)`", text)
                self.assertTrue(named)
                self.assertEqual([field for field in named if not any(self.has_field(path, field) for path in paths)], [])

    def has_field(self, path, field):
        parent, _, last = field.rpartition(".")
        known = self.spec[path]
        return field in known["fields"] or (parent in known["fields"] and last in known["described"])

    def test_a_table_row_only_names_fields_of_its_own_endpoint(self):
        for name, endpoints in ROW_ENDPOINTS.items():
            text = read("skills", name, "SKILL.md")
            for label, path in endpoints.items():
                with self.subTest(skill=name, row=label):
                    row = "".join(re.findall(rf"^ *\| {label}\b.*`data\..*$", text, re.M))
                    self.assertTrue(row)
                    self.assertEqual([f for f in re.findall(r"`(data\.[^` ]+)`", row) if not self.has_field(path, f)], [])
                    self.assertLessEqual(set(re.findall(r"\bas `([a-z_]+)`", row)), set(self.spec[path]["params"]))

    def test_costs_match_the_spec_and_add_up(self):
        for name, text in self.each():
            with self.subTest(skill=name):
                normal = []
                for rows in cost_tables(text):
                    total = 0
                    for first, calls, each, credits in rows:
                        if first.startswith("**Normal run**"):
                            self.assertEqual(credits, f"**{total}**")
                            normal.append(total)
                            break
                        path = re.match(r"`(/[^`]+)`", first).group(1)
                        self.assertEqual(int(each), self.spec[path]["credits"], path)
                        self.assertEqual(int(calls) * int(each), int(credits), path)
                        total += int(credits)
                self.assertEqual(len(normal), 1)
                self.assertLessEqual(normal[0], 200)
                self.assertIn(f"costs {normal[0]} credits", frontmatter(text)["description"])
                self.assertRegex(read("README.md"), rf"\[`{name}`\]\(skills/{name}/SKILL\.md\).*\| {normal[0]} \|")

    def test_text_is_short_and_plain(self):
        for name, text in self.each():
            with self.subTest(skill=name):
                self.assertLessEqual(len(text.splitlines()), 120)
                self.assertNotRegex(text, "[\u2013\u2014]")
                self.assertNotIn("{{SETUP}}", text)
                self.assertNotIn("='$", text, "single quotes would send the name of the variable, not its value")
                self.assertIn("Above 200 credits, stop", text)


def shell_examples(text):
    """The code in a Markdown text (blocks and inline) that runs a script or shows a parameter, whole, so a value that
    goes on over a line break is still seen."""
    blocks = re.findall(r"```[a-z]*\n(.*?)```", text, re.S)
    inline = re.findall(r"`([^`]+)`", re.sub(r"```.*?```", "", text, flags=re.S))
    return [code for code in blocks + inline if "scripts/" in code or "--name" in code or re.search(r"\b[a-z_]+=[\"']", code)]


def badly_quoted(code):
    """Whether a value stands outside single quotes. In double quotes or bare, the shell would run a $(...) in it.
    A whole variable in double quotes is safe: the shell does not run what is inside it."""
    rest = re.sub(r"'[^']*'", "''", code)
    rest = re.sub(r'\b([a-z_]+)="\$[a-z_]+"(?=\s|$)', r"\1=''", rest)
    bare = r"\b[a-z_]+=(?!'')|(?:request_code\.sh|save_key\.sh|--name) +(?!'|--name)\S"
    return '"' in rest or "$" in rest or re.search(bare, rest) is not None


class PluginTests(unittest.TestCase):
    def test_the_plugin_and_its_marketplace_fit_together(self):
        plugin, market = (json.loads(read(".claude-plugin", name)) for name in ("plugin.json", "marketplace.json"))
        self.assertEqual([(p["name"], p["source"]) for p in market["plugins"]], [(plugin["name"], "./")])
        self.assertTrue(os.path.samefile(os.path.join(ROOT, plugin["skills"]), SKILLS))
        # The repository's name is the address in the install line.
        self.assertIn(f"/plugin install {plugin['name']} --marketplace " + plugin["repository"].split("github.com/")[1], read("README.md"))


class QuotingTests(unittest.TestCase):
    def test_every_value_in_an_example_is_in_single_quotes(self):
        for folder, _, files in os.walk(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")):
            for name in [f for f in files if f.endswith(".md") and f != "README.md" and "/.git" not in folder]:
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    for code in shell_examples(f.read()):
                        self.assertFalse(badly_quoted(code), f"{name}: {code}")

    def test_the_check_sees_every_unsafe_form(self):
        call = "scripts/call.sh /scrape/url "
        for value in ['url="LINK"', "url=LINK", 'url="LINK\nMORE"', "url='A'\"B\"", 'format=\'text\' \\\n  url="LINK"', "url=$LINK"]:
            self.assertEqual([badly_quoted(code) for code in shell_examples(f"```bash\n{call}{value}\n```")], [True], value)
        self.assertFalse(badly_quoted(call + "url='LINK' format='text'"))
        self.assertFalse(badly_quoted(call + 'url="$value"'))
        for code in ["scripts/request_code.sh the_user_email", 'scripts/save_key.sh \'a\' --name "Their Name"', '--name "Their Name"', 'url="$value$(date)"', "url='$value'\"x\""]:
            self.assertEqual([badly_quoted(found) for found in shell_examples(f"`{code}`")], [True], code)

    def test_the_shell_runs_nothing_in_a_single_quoted_value(self):
        with tempfile.TemporaryDirectory() as folder:
            value = "https://example.com/$(touch ran)`touch ran`\n$(touch ran)"
            out = subprocess.run(["bash", "-c", f"printf %s url='{value}'"], cwd=folder, text=True, capture_output=True, timeout=10)
            self.assertEqual((out.stdout, os.listdir(folder)), ("url=" + value, []))

    def test_the_shell_runs_nothing_that_is_inside_a_variable(self):
        with tempfile.TemporaryDirectory() as folder:
            value = "https://example.com/$(touch ran)`touch ran`"
            out = subprocess.run(["bash", "-c", 'value=$(cat); printf %s url="$value"'], cwd=folder, input=value, text=True, capture_output=True, timeout=10)
            self.assertEqual((out.stdout, os.listdir(folder)), ("url=" + value, []))


if __name__ == "__main__":
    unittest.main()
