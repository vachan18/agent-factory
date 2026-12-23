"""Secrets in what the agent writes, runs and reads back, for the example guard.

Every fake secret is put together while the test runs. A complete one in this file would look real to secret
scanners, and GitHub would refuse the push.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import random
import string
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "examples" / "hooks" / "guard.py"
BASE62 = string.ascii_letters + string.digits
WORD = BASE62 + "_-"
HEX = "0123456789abcdef"


def load_guard():
    spec = importlib.util.spec_from_file_location("secrets_guard", GUARD)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load_guard()
rng = random.Random(20261224)


def rand(length: int, alphabet: str = BASE62) -> str:
    """Random text that starts and ends with a letter, and holds a digit."""
    return rng.choice("abcdef") + "7" + "".join(rng.choice(alphabet) for _ in range(length - 3)) + rng.choice("abcdef")


def private_key(kind: str = "RSA ", lines: int = 4, newline: str = "\n") -> str:
    body = newline.join(rand(64, BASE62 + "+/") for _ in range(lines))
    return f"-----BEGIN {kind}PRIVATE KEY-----{newline}{body}{newline}{rand(20)}=={newline}-----END {kind}PRIVATE KEY-----"


def jwt() -> str:
    parts = (json.dumps({"alg": "HS256", "typ": "JWT"}), json.dumps({"sub": rand(12), "iat": 1700000000}))
    header, body = (base64.urlsafe_b64encode(part.encode()).decode().rstrip("=") for part in parts)
    return f"{header}.{body}.{rand(43, WORD)}"


# The kind the guard must name, and a fake secret of that kind.
KNOWN = (
    *(("GitHub token", f"gh{letter}_" + rand(36)) for letter in "pousr"),
    ("GitHub token", "github_" + "pat_" + rand(22) + "_" + rand(59)),
    ("AWS access key ID", "AK" + "IA" + "".join(rng.choice("ABCDEFGHJKLMNPQR234567") for _ in range(16))),
    ("AWS access key ID", "AS" + "IA" + "".join(rng.choice("ABCDEFGHJKLMNPQR234567") for _ in range(16))),
    ("Google API key", "AI" + "za" + rand(35, WORD)),
    ("Google OAuth secret", "GOC" + "SPX-" + rand(28, WORD)),
    ("Google access token", "ya" + "29." + rand(60, WORD)),
    ("Azure client secret", rand(3) + "8" + "Q~" + rand(34)),
    ("GitLab token", "gl" + "pat-" + rand(20)),
    ("Slack token", "xo" + "xb-" + "402718365092-" + rand(24)),
    ("Slack token", "xa" + "pp-1-" + rand(30)),
    ("Slack webhook", "https://hooks.slack" + ".com/services/T" + rand(9).upper() + "/B" + rand(9).upper() + "/" + rand(24)),
    ("Stripe key", "sk" + "_live_" + rand(24)),
    ("Stripe key", "rk" + "_live_" + rand(24)),
    ("npm token", "np" + "m_" + rand(36)),
    ("PyPI token", "py" + "pi-AgEIcHlwaS5vcmc" + rand(70, WORD)),
    ("OpenAI key", "sk" + "-proj-" + rand(74, WORD)),
    ("OpenAI key", "sk" + "-" + rand(48)),
    ("Anthropic key", "sk" + "-ant-api03-" + rand(93, WORD)),
    ("Hugging Face token", "hf" + "_" + rand(34)),
    ("JSON web token", jwt()),
)
# Text with a secret in it, the secret, and its kind.
IN_CONTEXT = tuple(
    (text.replace("@@", value), value, kind)
    for text, value, kind in (
        ("aws_secret_access_key = @@", rand(40, BASE62 + "+/"), "secret value"),
        ('"SecretAccessKey": "@@",', rand(40, BASE62 + "+/"), "secret value"),
        ("DefaultEndpointsProtocol=https;AccountName=x;AccountKey=@@;EndpointSuffix=core", rand(86, BASE62 + "+/") + "==", "Azure key"),
        ("Endpoint=sb://x/;SharedAccessKeyName=a;SharedAccessKey=@@", rand(43, BASE62 + "+/") + "=", "Azure key"),
        ("git clone https://me:@@@git.corp.net/x.git", rand(20), "password in a URL"),
        ("DATABASE_URL=postgres://app:@@@db.internal:5432/x", rand(14), "password in a URL"),
        ("redis://:@@@cache:6379", rand(14), "password in a URL"),
        ("API_KEY=@@", rand(32), "secret value"),
        ("export MY_APP_API_KEY='@@'", rand(32, HEX), "secret value"),
        ('api_key: "@@"', rand(24), "secret value"),
        ('{"client_secret": "@@"}', rand(32), "secret value"),
        ('{\\"apiToken\\": \\"@@\\"}', rand(32), "secret value"),
        ('password: str = "@@"', rand(20), "secret value"),
        ("const authToken = '@@';", rand(40), "secret value"),
        ("secret := `@@`", rand(40), "secret value"),
        ("'token' => '@@',", rand(40), "secret value"),
        ("<password>@@</password>", rand(20), "secret value"),
        ("SECRET_KEY_BASE=@@", rand(64, HEX), "secret value"),
        ("$env:API_TOKEN = \"@@\"", rand(32), "secret value"),
        ("tool --api-key @@ run", rand(32), "secret value"),
        ("tool --password=@@", rand(20), "secret value"),
        ("curl -H 'Authorization: Bearer @@' https://x", rand(40), "secret value"),
        ("curl -H 'X-Api-Key: @@' https://x", rand(40), "secret value"),
        ("Server=db;User Id=app;Password=@@;", rand(20), "secret value"),
    )
)
# Ordinary text that only looks a little like a secret.
HARMLESS = (
    "API_KEY=your-key-here",
    "API_KEY=your_api_key_goes_here_123",
    "API_KEY=xxxxxxxxxxxxxxxxxxxxxxxx1",
    "API_KEY=<token>",
    "API_KEY=changeme",
    "API_KEY=1234567890123456789012",
    "API_KEY=${VAULT_API_KEY_2024_PROD}",
    "API_KEY=$(op read op://vault/item1/key2)",
    "api_key = process.env.API_KEY_2024_PROD",
    'api_key = os.environ["API_KEY_2024_PROD"]',
    "token = get_token_for_user_1234(client)",
    "token = await getAccessTokenV2Silently()",
    "password = settings.database1.password2",
    "secretName: my-app-prod-secret-2024-v2",
    "token: string",
    "tokenizer = 'bert-base-uncased-2024a1b2c3'",
    "max_tokens: 4096, tokens_used=123456789012345678",
    "password_hash = $2b$12$" + rand(40),
    "token_url: https://login.example.com/oauth2/v2.0/token",
    "secret_file=/run/secrets/db_password_v2_2024",
    "nextPageToken: " + rand(40),
    "client_secret_id=" + rand(8, HEX) + "-1b2c-4d5e-8f90-" + rand(12, HEX),
    "token = 3f2b8c1a-1b2c-4d5e-8f90-a1b2c3d4e5f6",
    "uses: actions/checkout@" + rand(40, HEX),
    "commit " + rand(40, HEX),
    "sha256: " + rand(64, HEX),
    "public_key = " + rand(64),
    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI" + rand(43) + " me@host",
    "-----BEGIN PUBLIC KEY-----\n" + rand(64) + "\n-----END PUBLIC KEY-----",
    "-----BEGIN CERTIFICATE-----\n" + rand(64) + "\n-----END CERTIFICATE-----",
    "Look for -----BEGIN RSA PRIVATE KEY----- in the file.",
    '"-----BEGIN PRIVATE KEY-----\\nfake\\n-----END PRIVATE KEY-----"',
    "re.compile('-----BEGIN [A-Z ]*PRIVATE KEY-----')",
    "AK" + "IAIOSFODNN7EXAMPLE",
    "aws_secret_access_key = wJalrXUtnFEMI/K7" + "MDENG/bPxRfiCYEXAMPLEKEY",
    "gh" + "p_" + "x" * 36,
    "grep -rE 'gh" + "p_[A-Za-z0-9]{36}' src",
    "https://user:password@host/x",
    "postgres://postgres:postgres@localhost:5432/app",
    "https://${USER}:${PASS_2024_TOKEN}@host",
    "https://example.com:8080/a@b",
    "class='sk-fading-circle sk-circle-12-of-many-more-names'",
    "The password must have 16 characters, 1 digit and a symbol.",
    "token: [REDACTED: GitHub token]",
)


def found(text: str) -> list[tuple[str, str]]:
    return [(text[start:end], kind) for start, end, kind in guard.find_secrets(text)]


class FindSecretsTests(unittest.TestCase):
    def test_known_formats_are_found(self) -> None:
        for kind, secret in KNOWN:
            for text in (secret, f"x = '{secret}'", f"a\n{secret}\nb", f'{{"log": "a\\n{secret}\\n"}}', f"?q=%20{secret}&x"):
                with self.subTest(kind=kind, text=text):
                    self.assertEqual(found(text), [(secret, kind)])

    def test_text_that_is_too_short_is_not_a_known_format(self) -> None:
        for kind, secret in KNOWN:
            with self.subTest(kind=kind):
                self.assertEqual(found(secret[: len(secret) // 3]), [])

    def test_private_keys_are_found_whole(self) -> None:
        keys = [private_key(kind) for kind in ("", "RSA ", "EC ", "OPENSSH ", "ENCRYPTED ")]
        keys.append(private_key(newline="\\n"))  # in JSON, as in a Google service account file
        keys.append(private_key().replace("-----\n", "-----\nProc-Type: 4,ENCRYPTED\nDEK-Info: AES-128-CBC,AB12\n\n", 1))
        keys.append(private_key("PGP ").replace("KEY-----", "KEY BLOCK-----"))
        for key in keys:
            with self.subTest(key=key[:40]):
                self.assertEqual(found(f"a\n{key}\nb"), [(key, "private key")])

    def test_a_private_key_that_is_cut_off_is_found(self) -> None:
        cut = private_key(lines=8)[:300]
        self.assertEqual(found("a\n" + cut), [(cut, "private key")])
        putty = "PuTTY-User-Key-File-3: ssh-rsa\nPublic-Lines: 1\n" + rand(64) + "\nPrivate-Lines: 2\n" + rand(64) + "\n" + rand(40)
        self.assertEqual([kind for _, kind in found(putty)], ["private key"])

    def test_secrets_are_found_by_their_name(self) -> None:
        for text, secret, kind in IN_CONTEXT:
            with self.subTest(text=text):
                self.assertEqual(found(text), [(secret, kind)])

    def test_most_random_values_are_found_by_their_name(self) -> None:
        for length, alphabet, least in ((16, BASE62, 0.8), (20, BASE62, 0.9), (32, BASE62, 0.98), (32, HEX, 0.99), (32, string.ascii_lowercase + string.digits, 0.95)):
            with self.subTest(length=length, alphabet=alphabet):
                values = ["".join(rng.choice(alphabet) for _ in range(length)) for _ in range(500)]
                hits = sum(found(f"api_key = '{value}'") == [(value, "secret value")] for value in values)
                self.assertGreaterEqual(hits / 500, least)

    def test_harmless_text_is_not_a_secret(self) -> None:
        for text in HARMLESS:
            with self.subTest(text=text):
                self.assertEqual(found(text), [])

    def test_several_secrets_are_found_in_order(self) -> None:
        (_, first), (_, second) = KNOWN[0], KNOWN[6]
        text = f"a={second}\ntoken={first}\n{private_key()}\n"
        self.assertEqual([kind for _, kind in found(text)], ["AWS access key ID", "GitHub token", "private key"])

    def test_no_real_looking_secret_is_in_the_repository(self) -> None:
        for path in (GUARD, Path(__file__), GUARD.with_name("README.md")):
            with self.subTest(path=path.name):
                self.assertEqual(found(path.read_text(encoding="utf-8")), [])

    def test_long_text_is_searched_quickly(self) -> None:
        pieces = ("a", "7a", "ghp_", "ghs_", "eyJ", "-eyJ", "eyJ0eXAiOiJK.", "sk-ant-", "-----BEGIN PRIVATE KEY-----", "-", "token=", "api_key ", "token_",
                  "password: str ", "://", "a://b:", "a://", "xoxb-", "AccountKey=", "Private-Lines: 1\n", "secret=" + rand(20) + "\n", "--token ", "\\", " ", "%20",
                  "hooks.slack.com/services/", "Bearer ", "key-", "A", "Q~", KNOWN[0][1] + "\n")
        for piece in pieces:
            with self.subTest(piece=piece):
                text = piece * (300_000 // len(piece))
                started = time.monotonic()
                guard.find_secrets(text)
                self.assertLess(time.monotonic() - started, 1.5)


def secret_of(kind: str) -> str:
    return next(secret for name, secret in KNOWN if name == kind)


TOKEN = secret_of("GitHub token")


class GuardTests(unittest.TestCase):
    def assert_blocked(self, call: dict, *reasons: str) -> None:
        reason = guard.check(call)
        self.assertIsNotNone(reason, call)
        for part in reasons:
            self.assertIn(part, reason)
        for _, secret in KNOWN:
            self.assertNotIn(secret, reason)

    def assert_allowed(self, call: dict) -> None:
        self.assertIsNone(guard.check(call), call)


class SecretsInCallsTests(GuardTests):
    """What the agent writes to files and sends in commands."""

    def test_writing_a_secret_is_blocked(self) -> None:
        for kind, secret in (*KNOWN, ("private key", private_key()), ("secret value", f"api_key = '{rand(32)}'")):
            for tool, args in (
                ("Write", {"file_path": "src/app.py", "content": f"x = 1\n{secret}\n"}),
                ("Edit", {"file_path": "src/app.py", "old_string": "a", "new_string": secret}),
                ("MultiEdit", {"file_path": "a.py", "edits": [{"old_string": "a", "new_string": "b"}, {"old_string": "c", "new_string": secret}]}),
                ("NotebookEdit", {"notebook_path": "a.ipynb", "new_source": secret}),
            ):
                with self.subTest(kind=kind, tool=tool):
                    self.assert_blocked({"tool_name": tool, "tool_input": args}, kind, "environment variable")
        for args in ({"path": "a.py", "file_text": TOKEN}, {"path": "a.py", "old_str": "a", "new_str": TOKEN}, {"filePath": "a.py", "newString": TOKEN}):
            for form in (args, json.dumps(args)):
                with self.subTest(copilot=form):
                    self.assert_blocked({"toolName": "edit", "toolArgs": form}, "GitHub token")

    def test_removing_a_secret_is_allowed(self) -> None:
        for args in (
            {"file_path": "a.py", "old_string": TOKEN, "new_string": "os.environ['TOKEN']"},
            {"file_path": "a.py", "edits": [{"old_string": TOKEN, "new_string": "x"}]},
            {"filePath": "a.py", "oldString": TOKEN, "newString": "x"},
            {"path": "a.py", "old_str": TOKEN, "new_str": "x"},
        ):
            with self.subTest(args=args):
                self.assert_allowed({"tool_name": "Edit", "tool_input": args})

    def test_a_patch_is_checked_by_the_lines_it_adds(self) -> None:
        def patch(*lines: str) -> str:
            return "\n".join(("*** Begin Patch", "*** Update File: a.py", "@@", *lines, "*** End Patch"))

        key = private_key().split("\n")
        for text in (patch(f"+token = '{TOKEN}'"), patch("-a", f"+{TOKEN}"), patch(*("+" + line for line in key)), patch(f"  +{TOKEN}")):
            for call in ({"toolName": "apply_patch", "toolArgs": text}, {"toolName": "apply_patch", "toolArgs": {"input": text}}):
                with self.subTest(blocked=text):
                    self.assert_blocked(call, "Blocked writing")
        for text in (patch(f"-token = '{TOKEN}'", "+token = os.environ['TOKEN']"), patch(f" {TOKEN}", "+x")):
            for call in ({"toolName": "apply_patch", "toolArgs": text}, {"toolName": "apply_patch", "toolArgs": {"input": text}}):
                with self.subTest(allowed=text):
                    self.assert_allowed(call)

    def test_sending_a_secret_in_a_command_is_blocked(self) -> None:
        half = len(TOKEN) // 2
        for tool, command in (
            ("Bash", f"curl -H 'Authorization: token {TOKEN}' https://api.github.com"),
            ("Bash", f"export GITHUB_TOKEN={TOKEN}"),
            ("Bash", f"git clone https://x-access-token:{TOKEN}@github.com/a/b"),
            ("Bash", f"echo {TOKEN[:half]}''{TOKEN[half:]}"),
            ("Bash", f"git commit -m 'Use {TOKEN}'"),
            ("Bash", f"cat > a.pem.txt <<'EOF'\n{private_key()}\nEOF"),
            ("PowerShell", f"$env:TOKEN = '{TOKEN}'"),
            ("PowerShell", "powershell -enc " + base64.b64encode(f"echo {TOKEN}".encode("utf-16-le")).decode()),
            ("run_in_terminal", f"set TOKEN={TOKEN}"),
        ):
            with self.subTest(command=command):
                self.assert_blocked({"tool_name": tool, "tool_input": {"command": command}}, "Blocked")

    def test_ordinary_calls_are_allowed(self) -> None:
        for text in HARMLESS:
            if "REDACTED" not in text:
                with self.subTest(text=text):
                    self.assert_allowed({"tool_name": "Write", "tool_input": {"file_path": "a.txt", "content": text}})
        # A search only reads. The agent may need it to find where a leaked token is used.
        self.assert_allowed({"tool_name": "Grep", "tool_input": {"pattern": TOKEN}})

    def test_writing_the_redaction_mark_into_a_file_is_blocked(self) -> None:
        # The agent read a redacted file. Writing it back would replace the real value with the mark.
        for kind in ("GitHub token", "secret value", "private key", "password in a URL"):
            with self.subTest(kind=kind):
                call = {"tool_name": "Write", "tool_input": {"file_path": "a.txt", "content": f"token: [REDACTED: {kind}]"}}
                self.assert_blocked(call, "[REDACTED: ...]", "real value")
        self.assert_allowed({"tool_name": "Write", "tool_input": {"file_path": "a.txt", "content": "It shows [REDACTED: ...] instead."}})
        self.assert_allowed({"tool_name": "Bash", "tool_input": {"command": "grep -rn '[REDACTED: GitHub token]' logs"}})


if __name__ == "__main__":
    unittest.main()
