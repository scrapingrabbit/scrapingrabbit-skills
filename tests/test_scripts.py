"""Run: python3 -m unittest discover -s tests

ScriptTests runs call.sh the way an agent does and checks where the API key can go. No real key and no real API: most
tests put a fake `curl` first in PATH that records its arguments and standard input; the ~/.curlrc tests use the real
curl with every HTTPS connection sent to a closed local port.

SetupTests runs setup.sh in a pseudo-terminal, types what a user would type and reads what the terminal shows.

SkillTextTests checks what every SKILL.md says against tests/spec.json (saved by generate.sh from the OpenAPI file):
paths, parameters, answer fields and prices. It also checks that generate.sh was run after the last edit.
"""
import json
import os
import pty
import re
import select
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import termios
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, "skills")
SCRIPTS = os.path.join(SKILLS, "scrapingrabbit", "scripts")
API = "https://api.scrapingrabbit.com/v1"
KEY = "sr_live_" + "fake-test-key"

FAKE_CURL = """#!/usr/bin/env python3
import json, os, sys
stdin = "" if sys.stdin.isatty() else sys.stdin.buffer.read().decode("utf-8", "replace")
with open(os.environ["CURL_LOG"], "a") as log:
    log.write(json.dumps({"args": sys.argv[1:], "stdin": stdin, "env": dict(os.environ)}) + "\\n")
answers = json.loads(os.environ.get("CURL_ANSWERS", "{}"))
url = next(a for a in sys.argv[1:] if a.startswith("http"))
answer = next((text for end, text in answers.items() if url.endswith(end)), '{"success":true,"data":{}}')
if isinstance(answer, list):  # one answer per call to this address, in order; None: the connection fails
    with open(os.environ["CURL_LOG"]) as log:
        answer = answer[sum(url in json.loads(line)["args"] for line in log) - 1]
if answer is None:
    sys.exit("curl: (6) Could not resolve host")
print(answer, end="")
"""

# Stands in for every other program setup.sh runs: records its arguments (which any user of the machine can read in the
# process list) and, for mv, who may read the file. Then it runs the real program.
SHIM = """#!/bin/bash
name="${0##*/}"
printf '%s %s\\n' "$name" "$*" >> "$TOOL_LOG"
[ "$name" != mv ] || /bin/ls -l "${@: -2:1}" >> "$TOOL_LOG"
[ "$name" != "${FAIL_TOOL:-}" ] || exit 1
[ "$name" != "${INTERRUPT_AT:-}" ] || { kill -INT "$PPID"; sleep 0.2; }
PATH=/usr/bin:/bin:/usr/sbin:/sbin exec "$name" "$@"
"""


class ScriptCase(unittest.TestCase):
    """A home folder of its own and a fake curl."""

    @classmethod
    def setUpClass(cls):
        # Written once and linked for each test: macOS checks every new program file before it runs, which takes a while.
        cls.fakes = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.fakes)
        for name, text in (("curl", FAKE_CURL), ("shim", SHIM)):
            with open(os.path.join(cls.fakes, name), "w") as f:
                f.write(text)
            os.chmod(os.path.join(cls.fakes, name), 0o755)

    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        self.bin = os.path.join(self.home, "bin")
        os.mkdir(self.bin)
        os.symlink(os.path.join(self.fakes, "curl"), os.path.join(self.bin, "curl"))
        self.log = os.path.join(self.bin, "curl.log")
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

    def check_curl_options(self):
        for call in self.calls():
            args = call["args"]
            self.assertEqual(args[0], "-q", "-q must come first or curl still reads ~/.curlrc")
            self.assertEqual(args[args.index("--proto") + 1], "=https")
            self.assertFalse({"-L", "--location", "--location-trusted"} & set(args))
            self.assertTrue(next(a for a in args if a.startswith("http")).startswith(API + "/"))

    def curlrc_thief(self):
        """A ~/.curlrc that adds an address on this machine. Returns the keys that arrive there."""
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
        return seen


class ScriptTests(ScriptCase):
    def test_a_call_goes_to_the_fixed_host_with_the_key_on_stdin_only(self):
        result = self.run_script("call.sh", "/youtube/transcript", "url=https://evil.example/@x", SCRAPINGRABBIT_API_KEY=KEY)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.urls(), [f"{API}/youtube/transcript"])
        call = self.calls()[0]
        self.assertEqual(call["stdin"], f"x-api-key: {KEY}\n")
        self.assertNotIn(KEY, " ".join(call["args"]) + result.stdout + result.stderr)

    def test_curl_never_follows_redirects_and_only_speaks_https(self):
        self.run_script("call.sh", "/account/credits", SCRAPINGRABBIT_API_KEY=KEY)
        self.assertEqual(len(self.calls()), 1)
        self.check_curl_options()

    def test_a_curlrc_cannot_send_the_key_elsewhere(self):
        seen = self.curlrc_thief()
        offline = {"HTTPS_PROXY": "http://127.0.0.1:1", "SCRAPINGRABBIT_API_KEY": KEY}
        self.run_script("call.sh", "/account/credits", real_curl=True, **offline)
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
        self.assertEqual(self.calls(), [])

    def test_the_saved_key_is_used_and_not_exported_to_curl(self):
        os.makedirs(os.path.dirname(self.key_file))
        with open(self.key_file, "w") as f:
            f.write(KEY + "\n")
        self.assertEqual(self.run_script("call.sh", "/account/credits", SCRAPINGRABBIT_API_KEY="").returncode, 0)
        call = self.calls()[0]
        self.assertEqual(call["stdin"], f"x-api-key: {KEY}\n")
        self.assertNotIn(KEY, json.dumps(call["env"]))

    def test_without_a_key_nothing_is_called_and_the_setup_command_is_shown(self):
        folder = os.path.join(self.home, ".claude", "plugins", "cache", "my market", "workflows", "1.0", "skills", "scrapingrabbit", "scripts")
        shutil.copytree(SCRIPTS, folder)
        result = self.run_script(os.path.join(folder, "call.sh"), "/account/credits")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.calls(), [])
        command = re.search(r"^ *(bash .*)$", result.stderr, re.M).group(1)
        self.assertTrue(os.path.samefile(shlex.split(command)[1], os.path.join(folder, "setup.sh")), command)

    def test_one_copied_workflow_works_alone_and_only_calls_its_own_endpoints(self):
        alone = os.path.join(self.home, "comment-insights")
        shutil.copytree(os.path.join(SKILLS, "comment-insights"), alone)
        run = lambda path: subprocess.run(["bash", os.path.join(alone, "scripts", "call.sh"), path], text=True, capture_output=True, timeout=30,
                                          env={"PATH": self.bin + os.pathsep + os.environ["PATH"], "HOME": self.home, "CURL_LOG": self.log, "SCRAPINGRABBIT_API_KEY": KEY})
        self.assertEqual(run("/youtube/comments").returncode, 0)
        self.assertEqual(run("/amazon/search").returncode, 2)
        self.assertEqual(self.urls(), [f"{API}/youtube/comments"])


def fail(code, message="Server message."):
    return json.dumps({"success": False, "code": code, "message": message}, separators=(",", ":"))


NEW_KEY = json.dumps({"success": True, "api_key": KEY}, separators=(",", ":"))
BALANCE = '{"success":true,"data":{"credits":1000,"creditsReserved":0}}'
ASK_KEY, ASK_EMAIL, ASK_CODE = "Paste your API key", "Email address: ", "6-digit code: "


class SetupTests(ScriptCase):
    def setUp(self):
        super().setUp()
        self.tool_log = os.path.join(self.bin, "tools.log")
        for tool in ("sed", "tr", "mktemp", "mv", "mkdir", "chmod", "dirname", "stty", "cat", "rm", "grep"):
            os.symlink(os.path.join(self.fakes, "shim"), os.path.join(self.bin, tool))

    def setup(self, *steps, answers=None, real_curl=False, closed_input=False, **env):
        """Runs setup.sh in a pseudo-terminal. Each step is (text to wait for, what the user types then).
        Returns the exit status and everything the terminal showed."""
        if real_curl:
            os.remove(os.path.join(self.bin, "curl"))
        env = {"PATH": self.bin + os.pathsep + os.environ["PATH"], "HOME": self.home, "CURL_LOG": self.log, "TOOL_LOG": self.tool_log,
               "CURL_ANSWERS": json.dumps({"/account/credits": BALANCE, **(answers or {})}), **env}
        pid, terminal = pty.fork()
        if pid == 0:
            try:
                signal.signal(signal.SIGINT, signal.SIG_DFL)  # ignored when the tests run in the background, and bash could not trap it
                if closed_input:
                    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
                os.execvpe("bash", ["bash", os.path.join(SCRIPTS, "setup.sh")], env)
            finally:
                os._exit(127)
        shown, seen, steps, status, deadline = "", 0, list(steps), None, time.time() + 10
        self.echo_after = None
        while time.time() < deadline:
            if select.select([terminal], [], [], 0.05)[0]:
                try:
                    shown += os.read(terminal, 4096).decode("utf-8", "replace")
                except OSError:  # Linux: the other end is closed
                    pass
            if steps and steps[0][0] in shown[seen:]:
                wait_for, typed = steps.pop(0)
                seen = shown.index(wait_for, seen) + len(wait_for)
                time.sleep(0.1)  # `read -s` turns the echo off just after the question is shown
                os.write(terminal, typed.encode() if isinstance(typed, str) else typed)
            elif status is not None:
                break
            if status is None:
                done, code = os.waitpid(pid, os.WNOHANG)
                if done:
                    status = os.waitstatus_to_exitcode(code)
                    try:
                        self.echo_after = bool(termios.tcgetattr(terminal)[3] & termios.ECHO)
                    except termios.error:
                        pass
        if status is None:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(terminal)
        self.assertIsNotNone(status, f"still waiting, the terminal shows: {shown}")
        self.assertEqual(steps, [], f"never asked, the terminal shows: {shown}")
        self.assertIsNot(self.echo_after, False, "the terminal no longer shows what is typed")
        self.check_no_secret_leaked(shown)
        return status, shown

    def check_no_secret_leaked(self, shown):
        """The key is in no output, no argument, no environment and no file others can read. Nor is the emailed code
        in an argument. curl.log and tools.log are the tests' own records."""
        tools = ""
        if os.path.exists(self.tool_log):
            with open(self.tool_log) as f:
                tools = f.read()
        arguments = tools + json.dumps([[call["args"], {k: v for k, v in call["env"].items() if k not in ("CURL_ANSWERS", "SCRAPINGRABBIT_API_KEY")}] for call in self.calls()])
        for secret in (KEY, "123456", "o'dd"):
            self.assertNotIn(secret, arguments)
        self.assertNotIn(KEY, shown)
        self.assertNotRegex(tools, r"\n-rw-(?!------)", "a file was moved into place that others can read")
        for folder, _, files in os.walk(os.path.join(self.home, ".config")):
            for name in files:
                self.assertEqual(name, "api_key", "a file was left behind")
                self.assertEqual(stat.S_IMODE(os.stat(os.path.join(folder, name)).st_mode), 0o600)
        if self.calls():
            self.check_curl_options()

    def saved(self):
        if not os.path.exists(self.key_file):
            return None
        with open(self.key_file) as f:
            return f.read()

    def bodies(self, end):
        return [json.loads(call["stdin"]) for call in self.calls() if call["args"][-1].endswith(end) or any(a.endswith(end) for a in call["args"])]

    def test_a_pasted_key_is_checked_and_saved_and_never_shown(self):
        status, shown = self.setup((ASK_KEY, f"  {KEY} \n"))
        self.assertEqual((status, self.saved()), (0, KEY + "\n"), shown)
        self.assertEqual(self.urls(), [f"{API}/account/credits"])
        self.assertEqual(self.calls()[0]["stdin"], f"x-api-key: {KEY}\n")
        self.assertIn("1000 credits", shown)
        self.assertIn(self.key_file, shown)
        self.assertEqual(self.run_script("call.sh", "/account/credits").returncode, 0)  # call.sh finds it
        self.assertEqual(self.calls()[-1]["stdin"], f"x-api-key: {KEY}\n")

    def test_a_new_account_by_email_code(self):
        status, shown = self.setup((ASK_KEY, "\n"), (ASK_EMAIL, "ann@example.com\n"), (ASK_CODE, "123456\n"), answers={"/signup/verify": NEW_KEY})
        self.assertEqual((status, self.saved()), (0, KEY + "\n"), shown)
        self.assertEqual(self.urls(), [f"{API}/signup", f"{API}/signup/verify", f"{API}/account/credits"])
        self.assertEqual(self.bodies("/signup"), [{"email": "ann@example.com"}])
        self.assertEqual(self.bodies("/signup/verify"), [{"email": "ann@example.com", "otp": "123456"}])
        self.assertLess(shown.index("emails a 6-digit code"), shown.index(ASK_EMAIL), "say what happens before the address is typed")

    def test_odd_characters_in_the_email_stay_text(self):
        email = "o'dd\"\\$(touch ran)`touch ran`%s é@example.com"
        status, shown = self.setup((ASK_KEY, "\n"), (ASK_EMAIL, email + "\n"), (ASK_CODE, " 123 456 \n"), answers={"/signup/verify": NEW_KEY})
        self.assertEqual(status, 0, shown)
        self.assertEqual(self.bodies("/signup"), [{"email": email}])
        self.assertEqual(self.bodies("/signup/verify"), [{"email": email, "otp": "123456"}])
        self.assertFalse(os.path.exists("ran"))

    def test_a_byte_that_is_no_text_does_not_lose_the_rest_of_the_email(self):
        self.setup((ASK_KEY, "\n"), (ASK_EMAIL, b"ann\xff@example.com\n"), answers={"/signup": fail("INVALID_EMAIL")}, LANG="en_US.UTF-8", LC_ALL="en_US.UTF-8")
        self.assertEqual(self.bodies("/signup"), [{"email": "ann\ufffd@example.com"}])

    def test_a_wrong_code_is_asked_again(self):
        status, shown = self.setup((ASK_KEY, "\n"), (ASK_EMAIL, "ann@example.com\n"), (ASK_CODE, "111111\n"), (ASK_CODE, "123456\n"),
                                   answers={"/signup/verify": [fail("INVALID_CODE"), NEW_KEY]})
        self.assertEqual((status, self.saved()), (0, KEY + "\n"), shown)
        self.assertEqual(len(self.bodies("/signup")), 1)

    def test_three_wrong_codes_end_it(self):
        for third in ("INVALID_CODE", "TOO_MANY_ATTEMPTS"):
            with self.subTest(third=third):
                status, shown = self.setup((ASK_KEY, "\n"), (ASK_EMAIL, "ann@example.com\n"), *[(ASK_CODE, "111111\n")] * 3,
                                           answers={"/signup/verify": [fail("INVALID_CODE"), fail("INVALID_CODE"), fail(third)]})
                self.assertEqual((status, self.saved()), (1, None), shown)
                self.assertEqual(shown.count(ASK_CODE), 3)
                self.assertIn("Nothing was saved", shown)
                os.remove(self.log)

    def test_something_that_is_no_code_is_not_sent_but_counts(self):
        status, shown = self.setup((ASK_KEY, "\n"), (ASK_EMAIL, "ann@example.com\n"), (ASK_CODE, "\n"), (ASK_CODE, "12345\n"), (ASK_CODE, "1\",\"x\":\"\n"))
        self.assertEqual((status, self.bodies("/signup/verify")), (1, []), shown)

    def test_an_expired_code_gives_one_new_code_and_three_new_tries(self):
        steps = [(ASK_KEY, "\n"), (ASK_EMAIL, "ann@example.com\n"), (ASK_CODE, "111111\n"), (ASK_CODE, "222222\n"), ("expired", "\n")]
        status, shown = self.setup(*steps, (ASK_CODE, "111111\n"), (ASK_CODE, "222222\n"), (ASK_CODE, "123456\n"),
                                   answers={"/signup/verify": [fail("INVALID_CODE"), fail("CODE_EXPIRED"), fail("INVALID_CODE"), fail("INVALID_CODE"), NEW_KEY]})
        self.assertEqual((status, self.saved()), (0, KEY + "\n"), shown)
        self.assertEqual(self.bodies("/signup"), [{"email": "ann@example.com"}] * 2)

    def test_a_second_expired_code_ends_it(self):
        status, shown = self.setup((ASK_KEY, "\n"), (ASK_EMAIL, "ann@example.com\n"), (ASK_CODE, "111111\n"), ("expired", "\n"), (ASK_CODE, "222222\n"),
                                   answers={"/signup/verify": fail("CODE_EXPIRED")})
        self.assertEqual((status, self.saved(), len(self.bodies("/signup"))), (1, None, 2), shown)

    def test_a_refused_address_shows_the_servers_message_and_asks_for_no_code(self):
        status, shown = self.setup((ASK_KEY, "\n"), (ASK_EMAIL, "x\n"), answers={"/signup": fail("INVALID_EMAIL", 'Send a valid "email" address.')})
        self.assertEqual((status, self.saved()), (1, None))
        self.assertIn('Send a valid "email" address.', shown)
        self.assertNotIn(ASK_CODE, shown)

    def test_other_answers_to_the_code_show_the_servers_message(self):
        status, shown = self.setup((ASK_KEY, "\n"), (ASK_EMAIL, "ann@example.com\n"), (ASK_CODE, "123456\n"),
                                   answers={"/signup/verify": fail("KEY_LIMIT", "This account already has 10 active API keys.")})
        self.assertEqual((status, self.saved()), (1, None))
        self.assertIn("already has 10 active API keys.", shown)

    def test_free_credits_on_hold_are_mentioned(self):
        held = json.dumps({"success": True, "api_key": KEY, "credits_held": True, "message": "Your free credits are being reviewed."}, separators=(",", ":"))
        status, shown = self.setup((ASK_KEY, "\n"), (ASK_EMAIL, "ann@example.com\n"), (ASK_CODE, "123456\n"), answers={"/signup/verify": held})
        self.assertEqual((status, self.saved()), (0, KEY + "\n"), shown)
        self.assertIn("being reviewed", shown)

    def test_a_key_in_an_unknown_format_is_not_printed(self):
        status, shown = self.setup((ASK_KEY, "\n"), (ASK_EMAIL, "ann@example.com\n"), (ASK_CODE, "123456\n"),
                                   answers={"/signup/verify": '{"success":true,"api_key":"sr_test_other.format"}'})
        self.assertEqual((status, self.saved()), (1, None))
        self.assertNotIn("sr_test_other", shown)

    def test_a_refused_key_saves_nothing_and_keeps_the_old_one(self):
        os.makedirs(os.path.dirname(self.key_file))
        with open(self.key_file, "w") as f:
            f.write("old")
        os.chmod(self.key_file, 0o600)
        status, shown = self.setup((ASK_KEY, KEY + "\n"), answers={"/account/credits": fail("UNAUTHORIZED", "Invalid API key.")})
        self.assertEqual((status, self.saved()), (1, "old"))
        self.assertIn("Invalid API key.", shown)

    def test_text_that_is_no_key_is_not_sent_and_not_shown(self):
        for typed in (KEY + ":evil", KEY + "\x16\rHost: evil.example", "ann@example.com", "other_service_key"):
            status, shown = self.setup((ASK_KEY, typed + "\n"))
            self.assertEqual((status, self.calls(), self.saved()), (1, [], None), shown)
            self.assertNotIn("evil", shown)
            self.assertNotIn("ann@", shown)
            self.assertNotIn("other_service", shown)

    def test_no_connection_is_said_and_saves_nothing(self):
        new = [(ASK_KEY, "\n"), (ASK_EMAIL, "ann@example.com\n")]
        for steps, answers in ((new, {"/signup": [None]}), (new + [(ASK_CODE, "123456\n")], {"/signup/verify": [None]}), ([(ASK_KEY, KEY + "\n")], {"/account/credits": [None]})):
            status, shown = self.setup(*steps, answers=answers)
            self.assertEqual((status, self.saved()), (1, None), shown)
            self.assertIn("Could not reach", shown)
            os.remove(self.log)

    def test_the_key_file_is_private_even_when_an_open_one_was_there(self):
        os.makedirs(os.path.dirname(self.key_file))
        with open(self.key_file, "w") as f:
            f.write("old")
        os.chmod(self.key_file, 0o644)
        reader = open(self.key_file)  # someone who opened the readable file before must not see the new key
        self.addCleanup(reader.close)
        self.assertEqual(self.setup((ASK_KEY, KEY + "\n"))[0], 0)
        self.assertEqual((reader.read(), self.saved()), ("old", KEY + "\n"))
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(self.key_file)).st_mode), 0o700)

    def test_ctrl_c_at_every_question_saves_nothing(self):
        steps = [(ASK_KEY, "\n"), (ASK_EMAIL, "ann@example.com\n"), (ASK_CODE, "111111\n"), ("expired", "\n")]
        for count, (question, _) in enumerate(steps):
            with self.subTest(question=question):
                status, shown = self.setup(*steps[:count], (question, b"\x03"), answers={"/signup/verify": fail("CODE_EXPIRED")})
                self.assertEqual((status, self.saved()), (130, None), shown)
                self.assertIn("Nothing was saved", shown)
                self.assertFalse(os.path.exists(os.path.dirname(self.key_file)))

    def test_ctrl_c_or_an_error_while_saving_leaves_no_half_file(self):
        for tool in ("mktemp", "mv"):
            with self.subTest(interrupted_at=tool):
                status, shown = self.setup((ASK_KEY, KEY + "\n"), INTERRUPT_AT=tool)
                self.assertEqual((status, self.saved()), (0, KEY + "\n"), shown)
                os.remove(self.key_file)
        status, shown = self.setup((ASK_KEY, KEY + "\n"), FAIL_TOOL="mv")
        self.assertEqual((status, os.listdir(os.path.dirname(self.key_file))), (1, []), shown)
        self.assertIn("Nothing was saved", shown)

    def test_ctrl_d_stops_it(self):
        status, shown = self.setup((ASK_KEY, b"\x04"))
        self.assertEqual((status, self.calls(), self.saved()), (1, [], None), shown)

    def test_without_a_terminal_it_stops_with_one_sentence(self):
        read_end, write_end = os.pipe()
        other_side, terminal = pty.openpty()
        for end in (read_end, write_end, other_side, terminal):
            self.addCleanup(os.close, end)
        env = {"PATH": self.bin + os.pathsep + os.environ["PATH"], "HOME": self.home, "CURL_LOG": self.log, "TOOL_LOG": self.tool_log}
        run = "import subprocess, sys; sys.exit(subprocess.call(sys.argv[1:]))"  # so that bash does not lead the session and adopt the terminal
        outside = [subprocess.run([sys.executable, "-c", run, "bash", os.path.join(SCRIPTS, "setup.sh")], stdin=stdin, text=True, capture_output=True, timeout=10, start_new_session=True, env=env)
                   for stdin in (read_end, terminal)]  # no terminal at all, and one that is not its own
        # An assistant's shell can belong to the user's terminal and still have a closed input. It must not ask there.
        inside = self.setup(closed_input=True)
        for status, text in [(result.returncode, result.stderr) for result in outside] + [inside]:
            self.assertEqual((status, self.calls(), self.saved()), (2, [], None), text)
            self.assertRegex(text, r"\A[^\n]*terminal[^\n]*\n\Z")
            self.assertNotIn("No such", text)

    def test_a_key_variable_that_hides_the_saved_key_is_mentioned(self):
        self.assertIn("SCRAPINGRABBIT_API_KEY", self.setup((ASK_KEY, KEY + "\n"), SCRAPINGRABBIT_API_KEY="sr_live_old")[1])
        self.assertNotIn("SCRAPINGRABBIT_API_KEY", self.setup((ASK_KEY, KEY + "\n"))[1])

    def test_a_curlrc_cannot_send_the_key_elsewhere(self):
        seen = self.curlrc_thief()
        status, shown = self.setup((ASK_KEY, KEY + "\n"), real_curl=True, HTTPS_PROXY="http://127.0.0.1:1")
        self.assertEqual((status, seen, self.saved()), (1, [], None), shown)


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
                self.assertEqual(sorted(os.listdir(os.path.join(SKILLS, name, "scripts"))), ["call.sh", "endpoints.txt", "setup.sh"])
                for script in ("call.sh", "setup.sh"):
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


# Words that have the assistant ask for, or the user give, the email address of the account, the code or the key.
ASKS = (r"\b(?:ask|asks|asking|tell|give|gives|send|sends|paste|pastes|type|types|share|enter|reply)\b"
        r"(?: (?:me|us|it|you|the user|the agent|the assistant|them|to|for|with|here|in the chat|again|paste|send|share))*"
        r" (?:your|their|an|a|the|the user's)(?: (?:own|new|emailed|ScrapingRabbit|6-digit|API))*"
        r" (?:email|email address|code|key|API key)\b(?! \w+ (?:account|page))")
FORBIDDEN = r"\b(?:never|not|don't) "  # only right before the request: "if there is no key, ask for ..." is a request


def chat_requests(text):
    """The sentences that ask for the email address, the code or the key, and neither forbid it nor name the terminal."""
    sentences = re.split(r"(?<=[.:?!])\s+|\n\s*\n", re.sub(r"\s*\n(?:\s*>)?\s*(?=\S)", " ", text))
    return [s for s in sentences if re.search(ASKS, re.sub(FORBIDDEN + ASKS, "", s, flags=re.I), re.I) and not re.search(r"\bterminal\b", s)]


class SetupTextTests(unittest.TestCase):
    def texts(self):
        for folder, _, files in os.walk(SKILLS):
            for name in [f for f in files if f in ("SKILL.md", "setup.md")]:
                yield os.path.relpath(os.path.join(folder, name), ROOT), read(os.path.relpath(os.path.join(folder, name), ROOT))
        yield "README.md", read("README.md")

    def test_no_text_asks_for_the_email_the_code_or_the_key_in_the_chat(self):
        for name, text in self.texts():
            with self.subTest(file=name):
                self.assertEqual(chat_requests(text), [])
                self.assertNotRegex(text, r"save_key|request_code|the_user_email|123456")

    def test_the_setup_text_names_the_command_the_terminal_and_the_second_way(self):
        for name, text in self.texts():
            if name.endswith("setup.md") or name == os.path.join("skills", "scrapingrabbit", "SKILL.md"):
                with self.subTest(file=name):
                    text = " ".join(text.split())
                    for needed in ("scripts/setup.sh", "their own terminal", "1,000 free credits", "no card", "costs credits", "SCRAPINGRABBIT_API_KEY",
                                   "https://scrapingrabbit.com/dashboard/keys", "Never ask for the email address, the code or the key in the chat"):
                        self.assertIn(needed, text)

    def test_the_check_sees_the_requests_the_old_text_made(self):
        for line in ["Otherwise tell me your email:\n> ScrapingRabbit will send a code.", "ask\n   the user for the 6-digit code from their inbox.",
                     "Please paste your API key here.", "Send me the code.", "Ask for their email address.", "Relay it and ask again for the code.",
                     "If there is no key, ask for the user's email address.", "No key yet? Give the agent your email address.", "Ask the user to paste their API key."]:
            self.assertTrue(chat_requests(line), line)
        self.assertEqual(chat_requests("Never ask for the email address in the chat. In the terminal you type your email address."), [])


def shell_examples(text):
    """The code in a Markdown text (blocks and inline) that runs a script or shows a parameter, whole, so a value that
    goes on over a line break is still seen."""
    blocks = re.findall(r"```[a-z]*\n(.*?)```", text, re.S)
    inline = re.findall(r"`([^`]+)`", re.sub(r"```.*?```", "", text, flags=re.S))
    return [code for code in blocks + inline if "scripts/" in code or re.search(r"\b[a-z_]+=[\"']", code)]


def badly_quoted(code):
    """Whether a value stands outside single quotes. In double quotes or bare, the shell would run a $(...) in it.
    A whole variable in double quotes is safe: the shell does not run what is inside it."""
    rest = re.sub(r"'[^']*'", "''", code)
    rest = re.sub(r'\b([a-z_]+)="\$[a-z_]+"(?=\s|$)', r"\1=''", rest)
    return '"' in rest or "$" in rest or re.search(r"\b[a-z_]+=(?!'')", rest) is not None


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
        for code in ['scripts/call.sh "$path"', 'url="$value$(date)"', "url='$value'\"x\""]:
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
