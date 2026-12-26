"""Secrets in what the agent writes, runs and reads back, for the example guard.

Every fake secret is put together while the test runs. A complete one in this file would look real to secret
scanners, and GitHub would refuse the push.
"""

from __future__ import annotations

import base64
import fnmatch
import importlib.util
import io
import json
import random
import shutil
import string
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from tests.growth import assert_fast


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
        # Only a whole word such as "id" or "min" makes a name harmless.
        ("password_admin=@@", rand(20), "secret value"),
        ("API_KEY_ANDROID=@@", rand(32), "secret value"),
        ("secretKeyProfile: @@", rand(32), "secret value"),
        ("ASYNC_TOKEN=@@", rand(32), "secret value"),
        ("homepage_token=@@", rand(32), "secret value"),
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
    "token_hash = " + rand(40),
    "accessKeyId: " + rand(24),
    "ACCESS_KEY_ID=" + rand(24),
    "next_page_token=" + rand(40),
    "API_KEY=a1b2a1b2a1b2a1b2a1b2",
    "API_KEY=$" + rand(30),
    "set API_KEY=%" + rand(30) + "%",
    "token: https://login.corp.net/" + rand(20) + "/token",
    "token_url: https://login.example.com/oauth2/v2.0/token",
    "secret_file=/run/secrets/db_password_v2_2024",
    "nextPageToken: " + rand(40),
    "client_secret_id=" + rand(8, HEX) + "-1b2c-4d5e-8f90-" + rand(12, HEX),
    "token = 3f2b8c1a" + "-1b2c-4d5e-8f90-a1b2c3d4e5f6",
    "uses: actions/checkout@" + rand(40, HEX),
    "commit " + rand(40, HEX),
    "sha256: " + rand(64, HEX),
    "public_key = " + rand(64),
    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI" + rand(43) + " me@host",
    "-----BEGIN PUBLIC KEY-----\n" + rand(64) + "\n-----END PUBLIC KEY-----",
    "-----BEGIN CERTIFICATE-----\n" + rand(64) + "\n-----END CERTIFICATE-----",
    "Look for -----BEGIN RSA PRIVATE" + " KEY----- in the file.",
    '"-----BEGIN PRIVATE' + ' KEY-----\\nfake\\n-----END PRIVATE KEY-----"',
    "re.compile('-----BEGIN [A-Z ]*PRIVATE KEY-----')",
    "AK" + "IAIOSFODNN7EXAMPLE",
    "aws_secret_access_key = " + "wJalrXUtnFEMI/K7" + "MDENG/bPxRfiCYEXAMPLEKEY",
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
        # The hooks README has one made-up password, to try the guard with.
        for path, expected in ((GUARD, []), (Path(__file__), []), (GUARD.with_name("README.md"), [("x7-made-up", "password in a URL")])):
            with self.subTest(path=path.name):
                self.assertEqual(found(path.read_text(encoding="utf-8")), expected)

    def test_long_text_is_searched_quickly(self) -> None:
        pieces = ("a", "7a", "ghp_", "ghs_", "eyJ", "-eyJ", "eyJ0eXAiOiJK.", "sk-ant-", "-----BEGIN PRIVATE KEY-----", "-", "token=", "api_key ", "token_",
                  "password: str ", "://", "a://b:", "a://", "xoxb-", "AccountKey=", "Private-Lines: 1\n", "secret=" + rand(20) + "\n", "--token ", "\\", " ", "%20",
                  "hooks.slack.com/services/", "Bearer ", "key-", "A", "Q~", KNOWN[0][1] + "\n")
        for piece in pieces:
            with self.subTest(piece=piece):
                assert_fast(self, lambda size: guard.find_secrets(piece * (size // len(piece))), 300_000)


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


SECRET_FILES = (
    "~/.netrc", "~/_netrc", "~/.git-credentials", "~/.pgpass", "~/.pypirc", "~/.vault-token", ".envrc", "~/.ssh/id_dsa", "~/.ssh/id_ed25519_sk",
    "id_ecdsa_sk", "certs/app.p12", "certs/app.pfx", "app.jks", "release.keystore", "me.ppk", "terraform.tfstate", "terraform.tfstate.backup",
    "credentials.json", "service-account.json", "service_account_prod.json", "~/.config/gcloud/application_default_credentials.json",
    "~/.terraform.d/credentials.tfrc.json", "~/.docker/config.json", "~/.kube/config", "~/.config/gh/hosts.yml",
    "C:\\Users\\me\\AppData\\Roaming\\GitHub CLI\\hosts.yml", "~/.config/gcloud/credentials.db", "~/.config/gcloud/access_tokens.db",
    "~/.config/gcloud/legacy_credentials/me/adc.json", "~/.azure/accessTokens.json", "~/.azure/msal_token_cache.json",
    "~/.azure/msal_token_cache.bin", "~/.azure/service_principal_entries.json", "~/.cargo/credentials.toml", "~/.cargo/credentials",
    "~/.aws/credentials", "~/.aws/sso/cache/a1.json", "~/.ssh/work_key", "/root/.ssh/deploy",
)
ORDINARY_FILES = (
    "~/.ssh/id_rsa.pub", "~/.ssh/config", "~/.ssh/config.d/work", "~/.ssh/known_hosts", "~/.ssh/known_hosts.old", "~/.ssh/authorized_keys",
    "~/.aws/config", ".npmrc", "prod.tfvars", "secrets.yml", "docker/config.json", "kube/config", "config.json", "hosts.yml", "src/credentials.py",
    "service-account.example.json", "credentials.example.json", "main.tf", "keystore.py", "docs/service-accounts.md",
)


class SecretFileTests(GuardTests):
    def setUp(self) -> None:
        # A guard of its own, with a folder next to it for guard-paths.txt.
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.hooks = self.root / ".claude" / "hooks"
        self.hooks.mkdir(parents=True)
        self.paths = self.hooks / "guard-paths.txt"
        patch = unittest.mock.patch.object(guard, "PROJECT_PATHS", self.paths)
        patch.start()
        self.addCleanup(patch.stop)

    def call(self, tool: str, **args: object) -> dict:
        return {"tool_name": tool, "cwd": str(self.root), "tool_input": args}

    def assert_file(self, path: str, blocked: bool) -> None:
        # Bash would read the backslashes in a Windows path as escapes, so it gets them doubled.
        in_bash = "cat '" + path + "'" if "\\" in path or " " in path else f"cat {path}"
        for call in (self.call("Read", file_path=path), self.call("Write", file_path=path, content="x"), self.call("Bash", command=in_bash)):
            with self.subTest(path=path, blocked=blocked, tool=call["tool_name"]):
                if blocked and " " in path and call["tool_name"] == "Bash":
                    continue
                if blocked:
                    self.assert_blocked(call, "secret file")
                else:
                    self.assert_allowed(call)

    def test_credential_files_are_blocked(self) -> None:
        for path in SECRET_FILES:
            self.assert_file(path, blocked=True)

    def test_files_next_to_them_are_allowed(self) -> None:
        for path in ORDINARY_FILES:
            self.assert_file(path, blocked=False)

    def test_file_patterns_that_can_match_them_are_blocked(self) -> None:
        for pattern in ("*.p12", "*.tfstate", "credentials*", "credentials*.json", "service-*.json", "**/.docker/*.json", "~/.kube/conf*", "~/.ssh/work*", ".netr*"):
            with self.subTest(blocked=pattern):
                self.assert_blocked(self.call("Bash", command=f"cat {pattern}"), "secret file")
                self.assert_blocked(self.call("Grep", pattern="x", glob=pattern), "secret file")
        for pattern in ("*.json", "**/*.json", "*.yml", "src/*.json", "package*.json", "*.tf", "docker/*.json", "~/.ssh/*.pub"):
            with self.subTest(allowed=pattern):
                self.assert_allowed(self.call("Bash", command=f"cat {pattern}"))
                self.assert_allowed(self.call("Grep", pattern="x", glob=pattern))

    def test_short_file_patterns_are_allowed(self) -> None:
        # They can match credentials.json or x.p12, but also a lot of ordinary files.
        self.paths.write_text("*.tfvars\nconfig.yml\n", encoding="utf-8")
        for pattern in ("a*", "c*", "con*", "x*", "x.*", "*_*", "src/c*"):
            with self.subTest(pattern=pattern):
                self.assert_allowed(self.call("Bash", command=f"ls {pattern}"))
        for pattern in ("cred*", "conf*", "*.tfv*"):
            with self.subTest(pattern=pattern):
                self.assert_blocked(self.call("Bash", command=f"ls {pattern}"), "secret file")

    def test_the_deny_rules_and_the_guard_protect_the_same_files(self) -> None:
        for name in ("claude-settings.json", "claude-sandbox-settings.json"):
            deny = json.loads(GUARD.with_name(name).read_text(encoding="utf-8"))["permissions"]["deny"]
            rules = [rule[5:-1] for rule in deny if rule.startswith("Read(") and not rule.startswith("Read(!")]
            exceptions = [rule[6:-1] for rule in deny if rule.startswith("Read(!")]
            for rule in rules:
                with self.subTest(settings=name, rule=rule):
                    self.assert_blocked(self.call("Read", file_path=rule.replace("**", "a").replace("*", "x")), "secret file")

            def denied(path: str) -> bool:
                last = path.rpartition("/")[2]
                if any(fnmatch.fnmatchcase(last, exception.rpartition("/")[2]) for exception in exceptions):
                    return False
                return any(fnmatch.fnmatchcase(path if "/" in rule else last, rule) for rule in rules)

            for path in SECRET_FILES:
                # Deny rules cannot make an exception inside ~/.ssh, so they name only the usual keys there. The
                # other two are not written as a path from this user's home folder.
                if path not in ("~/.ssh/work_key", "/root/.ssh/deploy") and "\\" not in path:
                    with self.subTest(settings=name, path=path):
                        self.assertTrue(denied(path))
            for path in ORDINARY_FILES:
                with self.subTest(settings=name, allowed=path):
                    self.assertFalse(denied(path))

    def test_ignoring_a_secret_file_is_allowed(self) -> None:
        for command in (
            "echo .env >> .gitignore", "echo '.env' >> .gitignore", 'echo ".env" >> .gitignore', "echo .env>>.gitignore", "echo '*.pem' >> .gitignore",
            "git check-ignore .env", "git check-ignore -v .env", "git check-ignore -q .env", "git check-ignore -v -n .env config/.env.local",
        ):
            for tool in ("Bash", "PowerShell", "run_in_terminal"):
                with self.subTest(tool=tool, command=command):
                    self.assert_allowed(self.call(tool, command=command))

    def test_ignoring_a_secret_file_does_not_allow_more(self) -> None:
        every_tool = ("Bash", "PowerShell", "run_in_terminal")
        cases = [(tool, command) for tool in every_tool for command in (
            "git check-ignore .env | xargs cat", "git check-ignore .env; cat .env", "git check-ignore .env && cat .env",
            "git check-ignore .env & cat .env", "git check-ignore .env\ncat .env", "git -c core.excludesFile=.env check-ignore -v x",
            "cat .env >> .gitignore", "echo x >> .env", "echo $(cat .env) >> .gitignore", "echo `cat .env` >> .gitignore",
            "echo .env > .gitignore", "echo '!.env' >> .gitignore", "echo .env >> .gitignore\ncat .env",
        )]
        # PowerShell does not continue a line that ends in a backslash: it runs the second line.
        cases += [(tool, f"git check-ignore a\\{end}cat .env") for tool in every_tool[1:] for end in ("\n", "\r\n")]
        for tool, command in cases:
            with self.subTest(tool=tool, command=command):
                self.assert_blocked(self.call(tool, command=command), "secret file")
        with unittest.mock.patch.object(guard, "link_target", lambda path, cwd: "/x/.env" if path == ".gitignore" else None):
            self.assert_blocked(self.call("Bash", command="echo foo >> .gitignore"), "secret file")

    def test_a_project_can_add_its_own_paths(self) -> None:
        self.paths.write_text("# Ours\n\n*.tfvars\n.npmrc\ndeploy/keys/\n/config/prod.yml\ndata/**/raw?.csv\n", encoding="utf-8")
        for path in ("prod.tfvars", "infra/a.tfvars", ".npmrc", "deploy/keys/a.txt", "deploy/keys/x/y", "./deploy//keys/a", "DEPLOY\\KEYS\\a",
                     "config/prod.yml", "data/a/b/raw1.csv", "data/raw1.csv", ".env", str(self.root / "deploy" / "keys" / "a")):
            self.assert_file(path, blocked=True)
        for path in ("a.tfvars.example", "deploy/readme.md", "keys/a.txt", "config/dev.yml", "data/raw12.csv", "npmrc"):
            self.assert_file(path, blocked=False)
        self.assert_blocked(self.call("Bash", command="cat deploy/keys/*"), "secret file")
        self.assert_blocked(self.call("Bash", command="ls *.tfvars"), "secret file")
        self.assert_blocked(self.call("Grep", pattern="x", path="deploy/keys"), "secret file")

    def test_a_project_can_make_exceptions(self) -> None:
        self.paths.write_text("!fixtures/test.pem\n!*.keystore\nsecret.keystore\n!.claude/hooks/\n!.env\n.env\n", encoding="utf-8")
        for path in ("fixtures/test.pem", "a/fixtures/test.pem", "debug.keystore"):
            self.assert_file(path, blocked=False)
        for path in ("test.pem", "fixtures/other.pem", "fixtures/test.pem/../../.env", "secret.keystore", ".env"):
            self.assert_file(path, blocked=True)
        self.assert_blocked(self.call("Write", file_path=".claude/hooks/guard-paths.txt", content="x"), "hook configuration")
        self.assert_blocked(self.call("Bash", command="echo '!*' > .claude/hooks/guard-paths.txt"), "hook configuration")
        self.assert_blocked(self.call("Bash", command="cat fixtures/test.pem .env"), "secret file")

    def test_a_path_file_that_cannot_be_read_blocks_every_call(self) -> None:
        self.paths.write_bytes(b"\xff\xfe\x00")
        self.assertEqual(self.run_guard({"tool_name": "Bash", "tool_input": {"command": "ls"}}), 2)
        self.paths.unlink()
        self.assertEqual(self.run_guard({"tool_name": "Bash", "tool_input": {"command": "ls"}}), 0)
        self.paths.write_bytes(b"\xef\xbb\xbf*.tfvars\r\n")  # as Notepad and PowerShell write it
        self.assertEqual(self.run_guard({"tool_name": "Read", "tool_input": {"file_path": "a.tfvars"}}), 2)

    def run_guard(self, call: dict) -> int:
        shutil.copy2(GUARD, self.hooks / "guard.py")
        command = [sys.executable, str(self.hooks / "guard.py")]
        return subprocess.run(command, input=json.dumps(call), capture_output=True, text=True, check=False).returncode


def claude_result(tool: str, response: object, event: str = "PostToolUse") -> dict:
    return {"hook_event_name": event, "tool_name": tool, "tool_input": {}, "tool_response": response}


class ToolOutputTests(unittest.TestCase):
    """Secrets in the output of a tool are hidden before the model reads it."""

    def test_claude_output_keeps_its_shape(self) -> None:
        key = private_key()
        cases = (
            ("Bash", {"stdout": f"A=1\nT={TOKEN}\n", "stderr": f"x {TOKEN}", "interrupted": False, "isImage": False},
             {"stdout": "A=1\nT=[REDACTED: GitHub token]\n", "stderr": "x [REDACTED: GitHub token]", "interrupted": False, "isImage": False}),
            ("Read", {"type": "text", "file": {"filePath": "a.txt", "content": f"k\n{key}\nend", "numLines": 9}},
             {"type": "text", "file": {"filePath": "a.txt", "content": "k\n[REDACTED: private key]\nend", "numLines": 9}}),
            ("mcp__x__y", [{"type": "text", "text": TOKEN}, {"type": "text", "text": "ok"}],
             [{"type": "text", "text": "[REDACTED: GitHub token]"}, {"type": "text", "text": "ok"}]),
            ("mcp__x__y", f"a {TOKEN} b", "a [REDACTED: GitHub token] b"),
        )
        for tool, response, expected in cases:
            with self.subTest(tool=tool, response=response):
                output = guard.redacted_result(claude_result(tool, response))["hookSpecificOutput"]
                self.assertEqual(output["hookEventName"], "PostToolUse")
                self.assertEqual(output["updatedToolOutput"], expected)
                self.assertIn("GitHub token" if tool != "Read" else "private key", output["additionalContext"])
                self.assertNotIn(TOKEN, json.dumps(output))

    def test_copilot_output_is_replaced(self) -> None:
        for call in (
            {"toolName": "bash", "toolArgs": {"command": "env"}, "toolResult": {"resultType": "success", "textResultForLlm": f"T={TOKEN}"}},
            {"hook_event_name": "PostToolUse", "tool_name": "bash", "tool_result": {"result_type": "success", "text_result_for_llm": f"T={TOKEN}"}},
        ):
            with self.subTest(call=call):
                output = guard.redacted_result(call)
                assert output
                self.assertEqual(output["modifiedResult"], {"resultType": "success", "textResultForLlm": "T=[REDACTED: GitHub token]"})
                self.assertIn("GitHub token", output["additionalContext"])

    def test_a_copilot_result_without_text_stays_text(self) -> None:
        output = guard.redacted_result({"toolName": "x", "toolResult": {"resultType": "success", "details": TOKEN}})
        self.assertEqual(output["modifiedResult"]["textResultForLlm"], "")

    def test_every_kind_is_redacted(self) -> None:
        for kind, secret in (*KNOWN, ("private key", private_key())):
            with self.subTest(kind=kind):
                output = guard.redacted_result(claude_result("Bash", {"stdout": f"a {secret} b"}))["hookSpecificOutput"]
                self.assertEqual(output["updatedToolOutput"], {"stdout": f"a [REDACTED: {kind}] b"})
        for text, secret, kind in IN_CONTEXT:
            with self.subTest(text=text):
                output = guard.redacted_result(claude_result("Bash", text))["hookSpecificOutput"]
                self.assertEqual(output["updatedToolOutput"], text.replace(secret, f"[REDACTED: {kind}]"))

    def test_output_without_a_secret_is_left_alone(self) -> None:
        for text in HARMLESS:
            with self.subTest(text=text):
                self.assertIsNone(guard.redacted_result(claude_result("Bash", {"stdout": text})))
        image = {"type": "image", "file": {"base64": TOKEN}}  # changing it would break the image
        self.assertIsNone(guard.redacted_result(claude_result("Read", image)))
        self.assertIsNone(guard.redacted_result(claude_result("Bash", None)))

    def run_guard(self, call: dict) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(GUARD)], input=json.dumps(call), capture_output=True, text=True, check=False)

    def test_the_hook_prints_the_new_output(self) -> None:
        result = self.run_guard(claude_result("Bash", {"stdout": TOKEN}))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["updatedToolOutput"], {"stdout": "[REDACTED: GitHub token]"})
        result = self.run_guard(claude_result("Bash", {"stdout": "rm -rf build and .env"}))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_a_failed_call_only_gets_a_warning(self) -> None:
        # No agent lets a hook change the text of an error.
        for call in (
            {"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "tool_input": {"command": "rm -rf x"}, "error": f"Exit code 1\n{TOKEN}"},
            {"toolName": "bash", "toolArgs": {"command": "x"}, "error": f"failed: {TOKEN}"},
            claude_result("Bash", f"Exit code 1\n{TOKEN}", "PostToolUseFailure") | {"error": TOKEN},
        ):
            with self.subTest(call=call):
                result = self.run_guard(call)
                self.assertEqual(result.returncode, 2)  # Both agents show the model the text of a hook that exits with 2.
                for stream in (result.stdout, result.stderr):
                    self.assertIn("GitHub token", stream)
                    self.assertNotIn(TOKEN, stream)
        result = self.run_guard({"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "tool_input": {}, "error": "Exit code 1"})
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_a_call_before_the_tool_runs_is_always_checked(self) -> None:
        call = claude_result("Bash", {"stdout": ""}, "PreToolUse") | {"tool_input": {"command": "rm -rf x"}, "error": ""}
        self.assertEqual(self.run_guard(call).returncode, 2)

    def test_a_guard_that_fails_after_the_call_says_so(self) -> None:
        stdin = io.TextIOWrapper(io.BytesIO(json.dumps(claude_result("Bash", "x")).encode()))
        stdout, stderr = io.TextIOWrapper(io.BytesIO()), io.TextIOWrapper(io.BytesIO())
        with (
            unittest.mock.patch.multiple(sys, stdin=stdin, stdout=stdout, stderr=stderr),
            unittest.mock.patch.object(guard, "redacted_result", side_effect=RuntimeError("broken rule")),
            unittest.mock.patch.object(guard, "report", guard.deny),
            unittest.mock.patch.object(guard, "faulthandler"),  # it needs a real stderr
        ):
            self.assertEqual(guard.main(), 2)
        for stream in (stdout, stderr):
            self.assertIn(b"could not check the output", stream.buffer.getvalue())
            self.assertIn(b"broken rule", stream.buffer.getvalue())


class GitHookTests(GuardTests):
    """A git hook that looks for secrets only helps when the agent cannot skip it."""

    def test_skipping_git_hooks_is_blocked(self) -> None:
        for command in (
            "git commit --no-verify -m x",
            "git commit -m x --no-verify",
            "git commit --no-veri -m x",
            "git commit -n -m x",
            "git commit -nm x",
            "git commit -anm 'x y'",
            "git commit -am x -n",
            "git -C repo commit -n -m x",
            "git -c user.name=a --no-pager commit -n -m x",
            "git add . && git commit -n -m x",
            "git comm''it --no-ver''ify -m x",
            "bash -c 'git commit -n -m x'",
            "git push --no-verify",
            "git push --no-verify origin main",
            "git merge --no-verify x",
            "git -c core.hooksPath=/dev/null commit -m x",
            "git -c core.hookspath= commit -m x",
            "git -c 'core.hooksPath=/dev/null' commit -m x",
            "git config core.hooksPath /dev/null",
            "git config --global core.hooksPath ''",
            "git config --local core.hooksPath=.x",
            "git config set core.hooksPath x",
            "git config --unset core.hooksPath",
            "git config unset core.hooksPath",
            "SKIP=gitleaks git commit -m x",
            "SKIP=ruff,gitleaks git commit -m x",
            "export SKIP=gitleaks",
        ):
            for tool in ("Bash", "run_in_terminal"):
                with self.subTest(tool=tool, command=command):
                    self.assert_blocked({"tool_name": tool, "tool_input": {"command": command}}, "git hooks")
        self.assert_blocked({"tool_name": "PowerShell", "tool_input": {"command": "$env:SKIP = 'gitleaks'; git commit -m x"}}, "git hooks")

    def test_ordinary_git_commands_are_allowed(self) -> None:
        for command in (
            "git commit -m x",
            "git commit -am 'Use -n and --no-verify'",
            "git commit -m 'Explain core.hooksPath x and SKIP=gitleaks'",
            "git commit -uno -m x",
            "git commit -Fnotes.txt",
            "git commit --no-edit --amend",
            "git commit -m x && echo -n done",
            "git push -n",
            "git push --dry-run",
            "git log -n 5",
            "git log --grep commit -n 5",
            "git log -n 3 -- commit",
            "git merge -n x",
            "git config core.hooksPath",
            "git config --get core.hooksPath 2>/dev/null",
            "git config --get core.hooksPath || echo none",
            "git config get core.hooksPath",
            "git config --local --get core.hooksPath x",
            "git config user.name x",
            "SKIP=ruff git commit -m x",
            "ls .git/hooks",
            "cat .git/hooks/pre-commit",
        ):
            with self.subTest(command=command):
                self.assert_allowed({"tool_name": "Bash", "tool_input": {"command": command}})
        self.assert_allowed({"tool_name": "Read", "tool_input": {"file_path": ".git/hooks/pre-commit"}})

    def test_changing_git_hooks_is_blocked(self) -> None:
        for command in (
            "rm .git/hooks/pre-commit",
            "echo exit 0 > .git/hooks/pre-commit",
            "chmod -x .git/hooks/pre-commit",
            "mv .git/hooks/pre-commit x",
            "sed -i s/a/b/ .git/hooks/pre-commit",
        ):
            with self.subTest(command=command):
                self.assert_blocked({"tool_name": "Bash", "tool_input": {"command": command}}, "hook configuration", "git hooks")
        self.assert_blocked({"tool_name": "Write", "tool_input": {"file_path": "/repo/.git/hooks/pre-commit", "content": "x"}}, "hook configuration")


if __name__ == "__main__":
    unittest.main()
