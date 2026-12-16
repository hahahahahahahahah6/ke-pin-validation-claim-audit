import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from ke_pin_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for text in ('We validate Kenya PINs.', 'Kenyan tax number validation is supported.',
                     'Check KRA PIN', 'verify ke pin'):
            self.assertEqual(claims(text), (True, False), text)
        self.assertEqual(claims('We do not validate KRA PIN.'), (False, True))
        self.assertEqual(claims('No Kenya PIN checking; verify ke pin.'), (True, True))
        self.assertEqual(claims(prose('```python\nvalidate KRA PIN\n```\n~~~\ncheck ke pin\n~~~')), (False, False))
        self.assertEqual(claims('Unrelated prose.'), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.ke.pin\nstdnum.ke.pin.validate(x)',
                       'from stdnum.ke import pin as tax\ntax.is_valid(x)',
                       'from stdnum.ke.pin import validate as check\ncheck(x)',
                       'from custom import is_valid_ke_pin\nis_valid_ke_pin(x)',
                       'obj.check_kenya_pin(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.ke.pin import validate\nvalidate = other\nvalidate(x)',
                       'from stdnum.ke import pin\npin = other\npin.validate(x)',
                       'def validate(x): pass\nvalidate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Kenya PINs.\n')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.ke.pin import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'ke_pin_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-ke-pin-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'app.py').write_text('from stdnum.ke.pin import is_valid\nis_valid(x)\n')
            (root / 'README.md').write_text('It does not validate KRA PIN.\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-ke-pin-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(run(str(root / 'missing')).returncode, 1)

    def test_self_audit(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
        result = subprocess.run([sys.executable, '-m', 'ke_pin_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_pin(self):
        from stdnum.ke import pin
        from stdnum.exceptions import InvalidFormat, InvalidLength
        for name in ('validate', 'is_valid', 'compact', 'format'):
            self.assertTrue(callable(getattr(pin, name)), name)
        self.assertFalse(hasattr(pin, 'calc_check_digit'))
        for value, expected in (('P051365947M', 'P051365947M'), ('A004416331M', 'A004416331M'), ('a004416331m', 'A004416331M'), ('  A004416331M  ', 'A004416331M'), ('A0044-16331-M', 'A004416331M'), ('|051365947M', '|051365947M')):
            self.assertEqual(pin.validate(value), expected)
            self.assertEqual(pin.compact(value), expected)
            self.assertEqual(pin.format(value), expected)
            self.assertTrue(pin.is_valid(value))
        for exc, values in ((InvalidLength, ('12345', 'A004416331MM', '')), (InvalidFormat, ('V1234567890', 'A0044163311', 'B004416331M'))):
            for value in values:
                with self.subTest(value=value), self.assertRaises(exc):
                    pin.validate(value)
                self.assertFalse(pin.is_valid(value))


if __name__ == '__main__':
    unittest.main()
